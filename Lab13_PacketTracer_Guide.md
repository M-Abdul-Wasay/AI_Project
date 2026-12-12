# Lab 13 — Open-Ended Lab (Cisco Packet Tracer) — Build Guide

**EE353: Computer Networks** · Deliverable: zip of 3 `.pkt` files.

> **How to use this:** For each task, open a **new** Packet Tracer file, drag in the devices
> listed, cable them exactly as the "Cabling" table says, then click each device → **CLI** tab
> and paste the config block for it. End-devices (PCs) use the Desktop → IP Configuration GUI.
> Save each file (`Task1.pkt`, `Task2.pkt`, `Task3.pkt`), then zip all three.
>
> **Device models used:** Router **2911**, Switch **2960**, plus PCs. All links are copper
> straight-through unless noted. After pasting a router/switch config, run `copy run start`.

---
---

# TASK 1 — Three Branches with Routing (OSPF)

**Scenario:** HQ, Branch A, Branch B — 3 routers, subnetting, verified ping.

### Devices
- 3 × Router **2911** → rename `R-HQ`, `R-BranchA`, `R-BranchB`
- 3 × Switch **2960** (one per branch LAN) — optional but clean
- 3 × PC (`PC-HQ`, `PC-A`, `PC-B`)

### Cabling
| From | Port | To | Port |
|------|------|----|------|
| R-HQ | G0/0 | SW-HQ | Fa0/1 |
| SW-HQ | Fa0/2 | PC-HQ | Fa0 |
| R-HQ | G0/1 | R-BranchA | G0/1 |
| R-HQ | G0/2 | R-BranchB | G0/1 |
| R-BranchA | G0/0 | SW-A → PC-A | — |
| R-BranchB | G0/0 | SW-B → PC-B | — |

> Router-to-router links use **Gigabit copper crossover** (or just copper straight — PT auto-MDIX handles it).

### IP Plan (subnetted from 192.168.0.0 + /30 WAN links)
| Segment | Network | Router IP | PC IP / GW |
|---------|---------|-----------|------------|
| HQ LAN | 192.168.1.0/24 | G0/0 = 192.168.1.1 | PC-HQ 192.168.1.10 / .1 |
| Branch A LAN | 192.168.2.0/24 | G0/0 = 192.168.2.1 | PC-A 192.168.2.10 / .1 |
| Branch B LAN | 192.168.3.0/24 | G0/0 = 192.168.3.1 | PC-B 192.168.3.10 / .1 |
| HQ↔A WAN | 10.0.0.0/30 | HQ .1 / A .2 | — |
| HQ↔B WAN | 10.0.0.4/30 | HQ .5 / B .6 | — |

### Config — R-HQ
```
enable
configure terminal
hostname R-HQ
interface g0/0
 ip address 192.168.1.1 255.255.255.0
 no shutdown
interface g0/1
 ip address 10.0.0.1 255.255.255.252
 no shutdown
interface g0/2
 ip address 10.0.0.5 255.255.255.252
 no shutdown
router ospf 1
 network 192.168.1.0 0.0.0.255 area 0
 network 10.0.0.0 0.0.0.3 area 0
 network 10.0.0.4 0.0.0.3 area 0
end
copy run start
```

### Config — R-BranchA
```
enable
configure terminal
hostname R-BranchA
interface g0/0
 ip address 192.168.2.1 255.255.255.0
 no shutdown
interface g0/1
 ip address 10.0.0.2 255.255.255.252
 no shutdown
router ospf 1
 network 192.168.2.0 0.0.0.255 area 0
 network 10.0.0.0 0.0.0.3 area 0
end
copy run start
```

### Config — R-BranchB
```
enable
configure terminal
hostname R-BranchB
interface g0/0
 ip address 192.168.3.1 255.255.255.0
 no shutdown
interface g0/1
 ip address 10.0.0.6 255.255.255.252
 no shutdown
router ospf 1
 network 192.168.3.0 0.0.0.255 area 0
 network 10.0.0.4 0.0.0.3 area 0
end
copy run start
```

### PCs (Desktop → IP Configuration)
- PC-HQ: IP `192.168.1.10`, mask `255.255.255.0`, GW `192.168.1.1`
- PC-A: IP `192.168.2.10`, mask `255.255.255.0`, GW `192.168.2.1`
- PC-B: IP `192.168.3.10`, mask `255.255.255.0`, GW `192.168.3.1`

### Verify (screenshot these)
- From PC-HQ command prompt: `ping 192.168.2.10` and `ping 192.168.3.10` → success.
- On R-HQ: `show ip ospf neighbor` (two neighbors) and `show ip route` (O routes for 192.168.2/3).

---
---

# TASK 2 — University Campus: VLANs + Inter-VLAN + DHCP + Wi-Fi + VoIP

**Scenario:** Administration, Academics, Library. Wired + wireless + VoIP.

### Devices
- 1 × Router **2911** (`R-Campus`)
- 1 × Switch **2960** (`SW-Campus`) — use a **2960-24TT** (enough ports)
- 3 × PC (one per dept), 1 × **Access Point-PT** (Library), 1 × **Laptop** (wireless client)
- 3 × **IP Phone** (one per dept) — drag "IP Phone" from End Devices

### VLAN / IP Plan (router-on-a-stick)
| VLAN | Name | Subnet | Router subif (gateway) |
|------|------|--------|------------------------|
| 10 | Admin | 192.168.10.0/24 | G0/0.10 = 192.168.10.1 |
| 20 | Academics | 192.168.20.0/24 | G0/0.20 = 192.168.20.1 |
| 30 | Library | 192.168.30.0/24 | G0/0.30 = 192.168.30.1 |
| 40 | Voice | 192.168.40.0/24 | G0/0.40 = 192.168.40.1 |

### Cabling
| From | Port | To | Port |
|------|------|----|------|
| R-Campus | G0/0 | SW-Campus | Fa0/1 (TRUNK) |
| SW-Campus | Fa0/2 | PC-Admin + Phone-Admin | (phone in, PC into phone) |
| SW-Campus | Fa0/3 | PC-Acad + Phone-Acad | |
| SW-Campus | Fa0/4 | PC-Lib + Phone-Lib | |
| SW-Campus | Fa0/5 | Access Point | Port 0 |

> **IP phone wiring:** cable switch → IP Phone, then IP Phone → PC. The phone passes data
> through to the PC on the data VLAN while it sits on the voice VLAN.

### Config — SW-Campus (switch)
```
enable
configure terminal
hostname SW-Campus
vlan 10
 name Admin
vlan 20
 name Academics
vlan 30
 name Library
vlan 40
 name Voice
exit
interface fa0/1
 switchport mode trunk
interface fa0/2
 switchport mode access
 switchport access vlan 10
 switchport voice vlan 40
interface fa0/3
 switchport mode access
 switchport access vlan 20
 switchport voice vlan 40
interface fa0/4
 switchport mode access
 switchport access vlan 30
 switchport voice vlan 40
interface fa0/5
 switchport mode access
 switchport access vlan 30
end
copy run start
```

### Config — R-Campus (router: subinterfaces, DHCP, VoIP/CME)
```
enable
configure terminal
hostname R-Campus
!
interface g0/0
 no shutdown
interface g0/0.10
 encapsulation dot1Q 10
 ip address 192.168.10.1 255.255.255.0
interface g0/0.20
 encapsulation dot1Q 20
 ip address 192.168.20.1 255.255.255.0
interface g0/0.30
 encapsulation dot1Q 30
 ip address 192.168.30.1 255.255.255.0
interface g0/0.40
 encapsulation dot1Q 40
 ip address 192.168.40.1 255.255.255.0
!
! ---- DHCP pools ----
ip dhcp excluded-address 192.168.10.1 192.168.10.5
ip dhcp excluded-address 192.168.20.1 192.168.20.5
ip dhcp excluded-address 192.168.30.1 192.168.30.5
ip dhcp excluded-address 192.168.40.1 192.168.40.5
!
ip dhcp pool ADMIN
 network 192.168.10.0 255.255.255.0
 default-router 192.168.10.1
ip dhcp pool ACAD
 network 192.168.20.0 255.255.255.0
 default-router 192.168.20.1
ip dhcp pool LIB
 network 192.168.30.0 255.255.255.0
 default-router 192.168.30.1
ip dhcp pool VOICE
 network 192.168.40.0 255.255.255.0
 default-router 192.168.40.1
 option 150 ip 192.168.40.1
!
! ---- VoIP Call Manager Express ----
telephony-service
 max-ephones 10
 max-dn 10
 ip source-address 192.168.40.1 port 2000
 auto assign 1 to 10
!
ephone-dn 1
 number 1001
ephone-dn 2
 number 2001
ephone-dn 3
 number 3001
end
copy run start
```

### End devices
- **PCs** (Admin/Acad/Lib): Desktop → IP Configuration → **DHCP**. They'll pull from their VLAN pool.
- **IP Phones:** click phone → Physical tab → drag the **power adapter** into the phone (so it
  powers on), OR rely on switch PoE. They auto-pull a voice-VLAN IP + register to CME and get a
  number (1001/2001/3001).
- **Access Point:** click AP → Config → set **SSID** `Library-WiFi` (optional WPA2 password).
- **Laptop (wireless):** Physical tab → power off → remove the copper module → add the
  **WPC300N** wireless module → power on → Desktop → PC Wireless → connect to `Library-WiFi`,
  set IP Configuration to **DHCP**.

### Verify (screenshot)
- PCs got DHCP addresses in the right subnets (`ipconfig`).
- Cross-VLAN ping, e.g. PC-Admin → PC-Lib.
- IP phones show numbers; call from one phone to another (dial `2001` from the Admin phone).
- Laptop associated to the AP and pinging its gateway.

---
---

# TASK 3 — Two Offices (Sales + Support): VLANs + DHCP + Redundancy

**Scenario:** Sales & Support; connectivity, redundancy, dynamic IP.

### Devices
- 1 × Router **2911** (`R-Biz`)
- 2 × Switch **2960** (`SW1`, `SW2`) — redundancy via **two trunk links** between them (EtherChannel)
- 2 × PC (`PC-Sales`, `PC-Support`)

### VLAN / IP Plan
| VLAN | Name | Subnet | Gateway (router subif) |
|------|------|--------|------------------------|
| 10 | Sales | 192.168.100.0/24 | G0/0.10 = 192.168.100.1 |
| 20 | Support | 192.168.200.0/24 | G0/0.20 = 192.168.200.1 |

### Cabling
| From | Port | To | Port |
|------|------|----|------|
| R-Biz | G0/0 | SW1 | Fa0/1 (TRUNK) |
| SW1 | Fa0/23 | SW2 | Fa0/23 | ← redundant link 1 |
| SW1 | Fa0/24 | SW2 | Fa0/24 | ← redundant link 2 (EtherChannel) |
| SW1 | Fa0/2 | PC-Sales | Fa0 |
| SW2 | Fa0/2 | PC-Support | Fa0 |

> The **two links** between SW1 and SW2 bundled as an EtherChannel (Port-Channel) give you
> redundancy — if one cable fails, the other carries traffic, with no spanning-tree loop.

### Config — SW1
```
enable
configure terminal
hostname SW1
vlan 10
 name Sales
vlan 20
 name Support
exit
interface fa0/1
 switchport mode trunk
interface range fa0/23 - 24
 channel-group 1 mode active
interface port-channel 1
 switchport mode trunk
interface fa0/2
 switchport mode access
 switchport access vlan 10
end
copy run start
```

### Config — SW2
```
enable
configure terminal
hostname SW2
vlan 10
 name Sales
vlan 20
 name Support
exit
interface range fa0/23 - 24
 channel-group 1 mode active
interface port-channel 1
 switchport mode trunk
interface fa0/2
 switchport mode access
 switchport access vlan 20
end
copy run start
```

### Config — R-Biz (inter-VLAN + DHCP)
```
enable
configure terminal
hostname R-Biz
interface g0/0
 no shutdown
interface g0/0.10
 encapsulation dot1Q 10
 ip address 192.168.100.1 255.255.255.0
interface g0/0.20
 encapsulation dot1Q 20
 ip address 192.168.200.1 255.255.255.0
!
ip dhcp excluded-address 192.168.100.1 192.168.100.5
ip dhcp excluded-address 192.168.200.1 192.168.200.5
ip dhcp pool SALES
 network 192.168.100.0 255.255.255.0
 default-router 192.168.100.1
ip dhcp pool SUPPORT
 network 192.168.200.0 255.255.255.0
 default-router 192.168.200.1
end
copy run start
```

### End devices
- PC-Sales & PC-Support: Desktop → IP Configuration → **DHCP**.

### Verify (screenshot)
- Both PCs got DHCP IPs (`ipconfig`).
- `ping` from PC-Sales → PC-Support (inter-VLAN works).
- On SW1: `show etherchannel summary` → Po1 shows both ports (redundancy proof).
- Unplug one SW1↔SW2 cable → ping still works → re-plug.

---
---

## Final deliverable
1. Save the three files: `Task1.pkt`, `Task2.pkt`, `Task3.pkt`.
2. Select all three → zip → `YourName_RegNo_Lab13.zip`.
3. Upload to LMS.

### Troubleshooting quick hits
- **Ping fails across routers (Task 1):** check `no shutdown` on every interface and that OSPF
  `network`/wildcard lines match. `show ip ospf neighbor` should list neighbors.
- **DHCP not working:** PC must be set to DHCP *after* the router config is applied; the router
  subinterface is the gateway/pool default-router.
- **Phones have no number:** make sure `telephony-service` + `ephone-dn` are configured and the
  phone pulled a VLAN 40 IP (option 150 must point to 192.168.40.1). Power the phone on.
- **Trunk not forming:** both sides need `switchport mode trunk`; router subif `encapsulation
  dot1Q <vlan>` must match the switch VLAN IDs.
