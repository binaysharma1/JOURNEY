firstly, i learned about the api design in project then implemented jwt token and auth system with otp implementation .

Docker is implemented and now its time for deployment.

## Deployment Lab Roadmap (Zero-Cost Local VPS + CI/CD)

Goal: Practice real-world Linux server administration, containerization, tunneling, and automated CI/CD deployment locally without cloud billing or credit cards.

### Architecture
`GitHub Actions` → `Cloudflare Tunnel` → `Arch Host (QEMU/KVM + libvirt)` → `Ubuntu Server VM (Docker + App)`

### Milestones
- [ done ] **Phase 1: Host Virtualization**
  - Install and configure `qemu-full`, `libvirt`, `virt-manager`, `dnsmasq`, and `iptables-nft` on Arch Linux.
  - Enable `libvirtd` and start the `default` NAT network.

  QEMU (qemu-full): The actual hypervisor/emulator that creates virtual CPUs, RAM, disks, and devices for your guest OS.

  libvirt: The management layer that sits on top of QEMU so you don't have to write huge raw QEMU commands. It handles VM configs, storage, and networking.

  virt-manager: The GUI frontend that talks to libvirt so you can easily create, inspect, and open consoles for your VMs.

  dnsmasq & iptables-nft: Provide lightweight DHCP/DNS and NAT routing so your VMs automatically get an IP address and internet access through your laptop's Wi-Fi/Ethernet.


- [ ] **Phase 2: Ubuntu Server VM & SSH**
  - Provision a lightweight Ubuntu Server VM (2 vCPU, 2–4 GB RAM, 20–30 GB disk).
  - Configure `openssh-server` with key-based authentication (`ssh-copy-id`) and a static DHCP lease for a predictable local IP.
- [ ] **Phase 3: Cloudflare Tunnel Exposure**
  - Install `cloudflared` and expose the app over HTTPS (Quick Tunnel for immediate testing; Named Tunnel + Cloudflare Access for persistent SSH/custom domain routing).
- [ ] **Phase 4: Containerized App Setup**
  - Install Docker Engine + Compose plugin inside the VM.
  - Run the application stack via `docker compose` (reverse proxy + app container).
- [ ] **Phase 5: CI/CD Pipeline**
  - Set up GitHub Actions to build and push images to GHCR.
  - Automate deployment to the VM (via self-hosted runner or SSH over Cloudflare Tunnel) to pull and restart containers on push to `main`.

