"""discovery.snmp.mibs — SNMP OID constants for topology MIBs."""

# SNMPv2-MIB
SYS_DESCR    = "1.3.6.1.2.1.1.1.0"
SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
SYS_UPTIME   = "1.3.6.1.2.1.1.3.0"
SYS_CONTACT  = "1.3.6.1.2.1.1.4.0"
SYS_NAME     = "1.3.6.1.2.1.1.5.0"
SYS_LOCATION = "1.3.6.1.2.1.1.6.0"

# IF-MIB
IF_TABLE          = "1.3.6.1.2.1.2.2"
IF_DESCR          = "1.3.6.1.2.1.2.2.1.2"      # ifDescr
IF_TYPE           = "1.3.6.1.2.1.2.2.1.3"      # ifType
IF_MTU            = "1.3.6.1.2.1.2.2.1.4"      # ifMtu
IF_SPEED          = "1.3.6.1.2.1.2.2.1.5"      # ifSpeed
IF_PHYS_ADDRESS   = "1.3.6.1.2.1.2.2.1.6"     # ifPhysAddress (MAC)
IF_ADMIN_STATUS   = "1.3.6.1.2.1.2.2.1.7"     # ifAdminStatus (1=up, 2=down, 3=testing)
IF_OPER_STATUS    = "1.3.6.1.2.1.2.2.1.8"     # ifOperStatus (1=up, 2=down, 3=testing, 4=unknown)
IF_ALIAS          = "1.3.6.1.2.1.31.1.1.1.18"  # ifAlias (description string)

# LLDP-MIB (IEEE 802.1AB)
LLDP_REM_TABLE       = "1.0.8802.1.1.2.1.4.1"
LLDP_REM_CHASSIS_ID  = "1.0.8802.1.1.2.1.4.1.1.5"   # lldpRemChassisId
LLDP_REM_PORT_ID     = "1.0.8802.1.1.2.1.4.1.1.7"   # lldpRemPortId
LLDP_REM_PORT_DESC   = "1.0.8802.1.1.2.1.4.1.1.8"   # lldpRemPortDesc
LLDP_REM_SYS_NAME    = "1.0.8802.1.1.2.1.4.1.1.9"   # lldpRemSysName
LLDP_REM_SYS_DESC    = "1.0.8802.1.1.2.1.4.1.1.10"  # lldpRemSysDesc

# CISCO-CDP-MIB
CDP_CACHE_TABLE       = "1.3.6.1.4.1.9.9.23.1.2.1.1"
CDP_CACHE_DEVICE_ID   = "1.3.6.1.4.1.9.9.23.1.2.1.1.6"   # cdpCacheDeviceId
CDP_CACHE_DEVICE_PORT = "1.3.6.1.4.1.9.9.23.1.2.1.1.7"   # cdpCacheDevicePort
CDP_CACHE_PLATFORM    = "1.3.6.1.4.1.9.9.23.1.2.1.1.8"   # cdpCachePlatform
CDP_CACHE_CAPABILITY  = "1.3.6.1.4.1.9.9.23.1.2.1.1.9"   # cdpCacheCapabilities
CDP_CACHE_ADDRESS      = "1.3.6.1.4.1.9.9.23.1.2.1.1.4"  # cdpCacheAddress (IP)
CDP_GLOBAL_RUN        = "1.3.6.1.4.1.9.9.23.1.3.1.0"      # cdpGlobalRun (1=enabled)

# BRIDGE-MIB
DOT1D_BASE_PORT_TABLE   = "1.3.6.1.2.1.17.1.4"     # dot1dBasePortTable
DOT1D_BASE_PORT_IF_INDEX = "1.3.6.1.2.1.17.1.4.1.2"  # dot1dBasePortIfIndex (port → ifIndex)
DOT1D_TP_FDB_TABLE       = "1.3.6.1.2.1.17.4.3"      # dot1dTpFdbTable
DOT1D_TP_FDB_PORT        = "1.3.6.1.2.1.17.4.3.1.2"  # dot1dTpFdbPort (MAC → port)
DOT1D_TP_FDB_STATUS      = "1.3.6.1.2.1.17.4.3.1.3"  # dot1dTpFdbStatus

# IP-MIB (ARP cache)
IP_NET_TO_PHYSICAL_TABLE = "1.3.6.1.2.1.4.35"      # ipNetToPhysicalTable (RFC 4293)
IP_NET_TO_PHYSICAL_PHYS_ADDRESS = "1.3.6.1.2.1.4.35.1.4"  # IP → MAC mapping
# Legacy IP-MIB (older devices)
IP_NET_TO_MEDIA_TABLE    = "1.3.6.1.2.1.4.22"      # ipNetToMediaTable (RFC 2011)
IP_NET_TO_MEDIA_PHYS_ADDRESS = "1.3.6.1.2.1.4.22.1.2"

# BGP4-MIB
BGP_PEER_TABLE      = "1.3.6.1.2.1.15.3"           # bgpPeerTable
BGP_PEER_REMOTE_AS  = "1.3.6.1.2.1.15.3.1.9"       # bgpPeerRemoteAs
BGP_PEER_REMOTE_ADDR = "1.3.6.1.2.1.15.3.1.1"      # bgpPeerRemoteAddr
BGP_PEER_STATE       = "1.3.6.1.2.1.15.3.1.2"       # bgpPeerState (1=idle, 2=connect, 3=active, 4=opensent, 5=openconfirm, 6=established)

# OSPF-MIB
OSPF_NBR_TABLE      = "1.3.6.1.2.1.14.10.1"        # ospfNbrTable
OSPF_NBR_ROUTER_ID  = "1.3.6.1.2.1.14.10.1.1.3"     # ospfNbrRtrId
OSPF_NBR_IP_ADDR    = "1.3.6.1.2.1.14.10.1.1.1"    # ospfNbrIpAddr
OSPF_NBR_STATE      = "1.3.6.1.2.1.14.10.1.1.6"     # ospfNbrState (1=down, 2=attempt, 3=init, 4=twoWay, 5=exchangeStart, 6=exchange, 7=loading, 8=full)
