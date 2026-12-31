# VNet — experimental self-managed WireGuard

**Status:** Configuration generation is covered by mock-key tests; live WireGuard connections have not been verified. Use the [Tailscale instructions](../README.md#3-remote-access-over-the-internet-tailscale) for the tested no-router-change route.

VNet is a local configuration generator for standard WireGuard, not a fully custom Tailscale-like mesh coordinator. It does not use Tailscale's control plane or relays. WireGuard is an open-source VPN protocol. You can use the existing app on Mac/iPhone/Windows/Android rather than writing or signing native VPN drivers.

Install the official WireGuard app on Mac and iPhone (https://www.wireguard.com/install/). On a Mac with Homebrew installed, get the CLI tools to generate real keys:

```bash
brew install wireguard-tools
```

Choose **one** topology. The V1 generator accepts a public IPv4 address or DNS hostname; it does not generate raw IPv6 endpoints.

### A. Direct home access (no own VPS needed)

Requires publicly reachable home IPv4, router control and inbound UDP allowed by your ISP. If your router's WAN IP is private, in 100.64.0.0/10, or differs from your observed public IPv4, you may be behind CGNAT or additional NAT. Ask your ISP or check your router before proceeding. Do not rely on comparing addresses alone if there is a second router.

Generate keys privately on your Mac (replace example with your public IPv4 or DNS name):

```bash
python3 vnet/generate.py --direct --endpoint YOUR_PUBLIC_IPV4 --output "$HOME/.vnet-private"
```

- Reserve the Mac's LAN address in the router and forward **UDP 51820 only** to that address. Never forward TCP 8787, SMB (445), or other local services.
- Import `mac.conf` from the private output directory into WireGuard on the Mac.
- Transfer `iphone.conf` securely to your iPhone and import it into WireGuard. Each device must receive only its own configuration; all contain secret private keys.
- Activate the Mac tunnel and the phone tunnel. If the public IP changes, update the phone endpoint or use DNS that tracks it.
- Continue to Step C below.

### B. Own hub server (works around home CGNAT)

Requires a Linux server that **you control**, with a public IPv4 or DNS name and inbound UDP. A VPS can cost money; a reachable server at another location works too. All peers connect outbound to that server, so no home router port forwarding is needed. This is a hub-and-spoke VPN, not peer-to-peer NAT hole punching. The hub can see decrypted inner VPN packets; use VCloud HTTPS so the file contents remain encrypted end to end.

Generate configs on your Mac:

```bash
python3 vnet/generate.py --endpoint YOUR_HUB_PUBLIC_IPV4 --output "$HOME/.vnet-private"
```

For more devices, add e.g. `--extra-client windows --extra-client android`. Export config directories with permissions 700 and files with 600; don't share or commit them. If regenerating, use a fresh output path. Never send your private keys to support.

On a dedicated Debian/Ubuntu Linux hub, install WireGuard and iptables, securely copy only `vnet0.conf` to `/etc/wireguard/vnet0.conf` and set ownership/permissions appropriately. Example commands, run on **your hub**, not the Mac:

```bash
sudo apt update
sudo apt install wireguard iptables
sudo install -m 600 ./vnet0.conf /etc/wireguard/vnet0.conf
sudo sysctl -w net.ipv4.ip_forward=1
echo 'net.ipv4.ip_forward=1' | sudo tee /etc/sysctl.d/99-vnet.conf
sudo systemctl enable --now wg-quick@vnet0
sudo wg show
```

Allow UDP 51820 in the hub firewall and hosting provider security rules, while preserving existing SSH/admin access. The generated hub config installs a dedicated iptables forwarding chain for VPN-origin traffic, allowing only VCloud TCP port 8787 to the Mac plus replies. It does not open any public HTTP port. The hub config assumes a standard iptables-compatible Linux setup and dedicated VNet interface; review PostUp/PostDown before running on a server with custom firewalls. Restrict hub input from VNet peers to only what you need, since they are trusted devices. If firewall managers reload rules, ensure the VNet forwarding policy remains applied. Do not use this example as a production multi-tenant firewall.

Import the Mac and iPhone configs into their WireGuard apps and activate them. Check `sudo wg show` on the hub for handshakes. On the iPhone, turn Wi-Fi off and test over mobile data. If there is no handshake, verify the public endpoint, firewall/UDP and keys.

### C. Run VCloud through your VNet

When the Mac's WireGuard tunnel is active, the Mac uses private IP `10.77.0.2`. Stop the previous VCloud server. Generate a different certificate for this VPN address:

```bash
./make-tls.sh 10.77.0.2 "$HOME/.vcloud/tls-vnet"
python3 server.py serve --listen 10.77.0.2 \
  --cert "$HOME/.vcloud/tls-vnet/server.crt" \
  --key "$HOME/.vcloud/tls-vnet/server.key"
```

Install and trust only the generated `tls-vnet/VCloud-CA.cer` on your authorized iPhone, following the [iPhone CA installation instructions](../README.md#install-the-certificate-on-your-iphone). With the WireGuard tunnel active, open:

**https://10.77.0.2:8787/**

If the tunnel and HTTPS connection are working, use the same VCloud login to access your shared folder. The Mac must be powered, connected, awake, and the disk must stay mounted. A temporary Terminal command `caffeinate -i` can prevent idle system sleep while plugged in; do not assume it overrides closing the MacBook lid. Use the VPN itself as the public-facing service, not VCloud HTTP.

An explicit `--private-http` switch is included for disposable tests on a trusted encrypted tunnel, but HTTPS is recommended (mandatory for privacy against a hub operator). Do not use this switch on public networks.


See the [README](../README.md#security-and-limitations) for security guidance and the [WireGuard installation guide](https://www.wireguard.com/install/).
