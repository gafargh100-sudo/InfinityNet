# Safety, Privacy and Legal Principles

INFINITY NET is for networks and internet connections the operator owns or is explicitly authorized to use.

## Not in scope
- Bypassing ISP or mobile-carrier billing
- Exploiting captive portals or access controls
- Accessing networks without permission
- Intercepting private traffic or credentials
- Reselling connectivity without the required permissions or agreements

## Control-plane versus network enforcement

Customer records, service status, device ownership, and backend check-in decisions are management-plane controls. A suspended customer is prevented from using the INFINITY NET device check-in API when a linked device authenticates, but this does not remove Wi-Fi association, block packets, change router firewall rules, or terminate an internet session. Do not advertise account suspension as network disconnection until a supported gateway integration has been implemented and verified on authorized hardware.

Bandwidth policy assignments and device-reported usage are also not router-enforced or router-verified unless explicitly proven by a tested gateway adapter.

## Security baseline
- Use WPA2-AES or WPA3 where supported; disable obsolete encryption.
- Change default router administrator credentials.
- Keep router firmware and gateway software updated.
- Disable remote administration unless there is a documented, secured need.
- Use firewall rules that deny unsolicited inbound traffic by default.
- Keep management interfaces separate from customer devices.
- Store only the minimum customer data required and protect it.
- Never log passwords, authentication secrets, or message contents.

## Nigeria
Before offering connectivity to the public or operating as an ISP, verify current requirements with the Nigerian Communications Commission (NCC) and obtain qualified local legal/regulatory advice. Requirements can depend on the service model, infrastructure, geographic scope and commercial arrangement.

This document is project guidance, not legal advice.
