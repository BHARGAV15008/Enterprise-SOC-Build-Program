"""enterprise.sso.ldap_adapter — LDAP/AD authentication adapter.

Uses ldap3 (pure Python, no system OpenLDAP needed).
Supports: simple bind, LDAPS (TLS), group-based role mapping.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .roles import Role, role_from_groups

try:
    from ldap3 import Server, Connection, ALL, SUBTREE, ALL_ATTRIBUTES
    from ldap3.core.exceptions import LDAPException
    HAS_LDAP = True
except ImportError:
    HAS_LDAP = False


@dataclass
class LDAPConfig:
    """LDAP/AD server configuration."""
    server_url: str = "ldap://ad.customer.internal:389"
    bind_dn: str = ""                  # service account DN for search
    bind_password: str = ""
    search_base: str = ""              # e.g., "DC=customer,DC=internal"
    search_filter: str = "(sAMAccountName={username})"
    use_tls: bool = False               # use LDAPS (636) instead of LDAP (389)
    use_starttls: bool = False          # upgrade plain LDAP to TLS
    group_attribute: str = "memberOf"
    admin_group: str = "CN=SOC-Admins,DC=customer,DC=internal"
    operator_group: str = "CN=SOC-Operators,DC=customer,DC=internal"
    auditor_group: str = "CN=SOC-Auditors,DC=customer,DC=internal"


@dataclass
class LDAPUser:
    """Authenticated LDAP user."""
    username: str
    dn: str                             # distinguished name
    email: str | None = None
    display_name: str | None = None
    groups: list[str] = field(default_factory=list)
    role: Role = Role.READ_ONLY_AUDITOR


class LDAPAdapter:
    """LDAP/AD authentication adapter.

    Usage:
        adapter = LDAPAdapter(config)
        user = adapter.authenticate("jdoe", "password123")
        if user:
            print(f"Authenticated: {user.username} as {user.role}")
        else:
            print("Authentication failed")
    """

    def __init__(self, config: LDAPConfig):
        self.config = config

    def authenticate(self, username: str, password: str) -> LDAPUser | None:
        """Authenticate a user via LDAP bind.

        Returns an LDAPUser on success, None on failure.
        """
        if not HAS_LDAP:
            return None

        # Build the user DN
        user_dn = self.config.search_filter.format(username=username)
        # If the filter doesn't produce a full DN, use the search approach
        if "=" in user_dn:
            user_dn = username

        server = Server(
            self.config.server_url,
            use_ssl=self.config.use_tls,
            get_info=ALL,
        )

        try:
            # Try direct bind with the user's credentials
            conn = Connection(
                server,
                user=user_dn if "=" in user_dn else f"{username}@{self._domain_from_dn()}",
                password=password,
                auto_bind=True,
            )
        except LDAPException:
            # Try search-bind approach: bind as service account, search for user, then bind as user
            try:
                conn = Connection(
                    server,
                    user=self.config.bind_dn,
                    password=self.config.bind_password,
                    auto_bind=True,
                )
                search_filter = self.config.search_filter.format(username=username)
                conn.search(
                    search_base=self.config.search_base,
                    search_filter=search_filter,
                    attributes=[ALL_ATTRIBUTES],
                )
                if not conn.entries:
                    return None
                user_entry = conn.entries[0]
                user_dn = user_entry.entry_dn
                # Now bind as the user
                conn.unbind()
                conn = Connection(server, user=user_dn, password=password, auto_bind=True)
            except LDAPException:
                return None

        # Get user attributes + groups
        user = self._build_user(conn, username, user_dn)
        conn.unbind()
        return user

    def _build_user(self, conn: Any, username: str, user_dn: str) -> LDAPUser:
        """Extract user attributes + groups from the LDAP connection."""
        groups: list[str] = []
        email = None
        display_name = None

        try:
            conn.search(
                search_base=user_dn,
                search_filter="(objectClass=*)",
                attributes=[self.config.group_attribute, "mail", "displayName", "cn"],
            )
            if conn.entries:
                entry = conn.entries[0]
                group_attr = entry.get(self.config.group_attribute)
                if group_attr:
                    groups = list(group_attr.values()) if hasattr(group_attr, "values") else [str(group_attr)]
                mail = entry.get("mail")
                if mail:
                    email = str(mail)
                name = entry.get("displayName") or entry.get("cn")
                if name:
                    display_name = str(name)
        except Exception:
            pass

        role = role_from_groups(groups)
        return LDAPUser(
            username=username,
            dn=user_dn,
            email=email,
            display_name=display_name,
            groups=groups,
            role=role,
        )

    def _domain_from_dn(self) -> str:
        """Extract a domain from the search base for UPN-style auth."""
        parts = self.config.search_base.split(",")
        domain_parts = []
        for part in parts:
            part = part.strip()
            if part.upper().startswith("DC="):
                domain_parts.append(part[3:])
        return ".".join(domain_parts) if domain_parts else "internal"

    def is_configured(self) -> bool:
        """Check if LDAP is fully configured."""
        return bool(
            self.config.server_url and
            self.config.search_base and
            (self.config.bind_dn or True)  # service account is optional for direct bind
        )

    def status(self) -> dict:
        return {
            "ldap_available": HAS_LDAP,
            "configured": self.is_configured(),
            "server_url": self.config.server_url,
            "search_base": self.config.search_base,
            "use_tls": self.config.use_tls,
        }
