firstly, i learned about the api design here then implemented jwt token and auth system with otp implementation .

Docker is implemented and now its time for deployment.

## Deployment Lab Roadmap (Zero-Cost Local VPS + CI/CD)

Goal: Practice real-world Linux server administration, containerization, tunneling, and automated CI/CD deployment locally without cloud billing or credit cards.

### Architecture
`GitHub Actions` → `Cloudflare Tunnel` → `Arch Host (QEMU/KVM + libvirt)` → `Ubuntu Server VM (Docker + App)`

### Milestones
- [ ] **Phase 1: Host Virtualization**
  - Install and configure `qemu-full`, `libvirt`, `virt-manager`, `dnsmasq`, and `iptables-nft` on Arch Linux.
  - Enable `libvirtd` and start the `default` NAT network.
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

