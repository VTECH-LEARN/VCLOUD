# VCloud

**Your files. Your hardware. Your private network.**

VCloud v1.0.0 is a lightweight, self-hosted personal file server. Turn a Mac or Linux machine and an existing external hard drive into browser-accessible personal storage. Files remain on the selected local disk; a VCloud account, cloud-storage subscription, or third-party file-storage service is not required.

V1 is a personal-use prototype, not a production-hardened or security-audited alternative to a commercial cloud service.

## Features

- Browse folders, search and sort within a folder.
- Upload multiple files, download files, create folders, and rename files/folders.
- Preview supported images, audio, and video; seek in supported media without downloading the whole file.
- Monitor the shared disk's available capacity.
- Sign in with a local account; passwords are stored as salted scrypt hashes.
- Responsive web interface for desktop and mobile, without external fonts, scripts, analytics, or advertisements.
- Optional HTTPS and private remote access through Tailscale.
- Experimental VNet generator for self-managed WireGuard configurations.

## How it works

```mermaid
flowchart LR
    Phone["iPhone / other authorized device"] <-->|"Encrypted private network + HTTPS"| Mac["Mac or Linux · VCloud"]
    Mac <-->|"File operations"| Disk["Dedicated folder on local disk"]
```

For internet access, the recommended V1 configuration uses Tailscale. It does not require opening VCloud's port on the home router. Direct device connections are preferred when available; encrypted relay connections may be used otherwise. Tailscale's hosted coordination service is still a dependency in this setup. VCloud itself does not upload your files to a storage provider.

## Requirements

- Mac (including Apple Silicon) or Linux host with Python 3.10 or later.
- Existing writable directory; an external hard disk is optional.
- Modern web browser.
- OpenSSL command-line utility for the included HTTPS certificate helper.
- Tailscale on both devices for the recommended remote-access method, or WireGuard for experimental VNet.

No external Python packages, Node.js server, database, or Docker installation is required.

## 1. Install and run locally

Download and extract the repository archive, or clone the repository after it is published. Open Terminal and change into the extracted project directory, for example:

```bash
cd ~/Downloads/VCloud-v1
python3 --version
chmod +x start.command make-tls.sh
```

Use a dedicated existing folder, such as a directory on an already-mounted external drive or a test folder inside your home directory. Do not format your disk or share your entire home directory.

### Recommended: initialize manually (Mac or Linux)

```bash
mkdir -p "$HOME/VCloudFiles"
python3 server.py init --root "$HOME/VCloudFiles" --username owner
python3 server.py serve
```

For an external disk on macOS, replace the folder path in the init command with the actual shared directory, for example `/Volumes/MyDisk/VCloud`. Create that directory before initializing. On Linux, use the actual mounted disk path.

Choose a strong password (at least 12 characters) when prompted. There is no default password. If you already initialized VCloud, skip the init step: your existing username, password and shared folder will remain unchanged.

Open **http://127.0.0.1:8787/** on the host and sign in using the account you created.

### Optional: macOS launcher

Run `./start.command` instead of the manual setup. On first use, it prompts for a folder and password using the original V1 default username, `vishal`. To use another username, use the manual initialization above. The launcher opens the local browser; it does not start remote-access HTTPS.

### Stop and restart

- Stop the running server by pressing **Control+C** in its Terminal window.
- Restart a local-only server with `python3 server.py serve`.
- Account configuration is stored in `~/.vcloud/config.json`, outside the repository and shared folder. Keep it private.
- A different state location can be supplied before the subcommand using `--state`; use the same state location when starting that installation.
- macOS may request permission for Terminal to access removable drives.

## 2. Access VCloud over the same Wi-Fi (HTTPS)

1. Connect the phone and host to the same trusted Wi-Fi.
2. Find the Mac's LAN IPv4 address with `ipconfig getifaddr en0`. If that returns nothing, inspect System Settings > Wi-Fi > Details > TCP/IP. On Linux, check your active network interface's address.
3. Stop any existing VCloud server and run the commands below from the repository directory. Replace the example IPv4 address with your host's actual LAN address.

```bash
LAN_IP=192.168.1.10
./make-tls.sh "$LAN_IP" "$HOME/.vcloud/tls-lan"
python3 server.py serve --listen "$LAN_IP" \
  --cert "$HOME/.vcloud/tls-lan/server.crt" \
  --key "$HOME/.vcloud/tls-lan/server.key"
```

Install the newly generated public CA certificate on the phone using the [certificate steps below](#install-the-certificate-on-your-iphone). The file to transfer for this method is `~/.vcloud/tls-lan/VCloud-CA.cer`.

Open **https://192.168.1.10:8787/** on the phone, replacing the IP with the actual LAN IP. A changing LAN IP requires a new certificate, because it is issued to a specific address. Do not forward port 8787 on the router.

## 3. Remote access over the internet (Tailscale)

**Verified setup:** VCloud running on a Mac was accessed successfully from an iPhone on mobile data using Tailscale and HTTPS. No home-router configuration change was needed in that test.

This is the recommended choice for a home connection behind CGNAT or another NAT, when public IPv4/port forwarding is unavailable. It is not a fully independent replacement for Tailscale.

### Step 1 — Connect both devices to Tailscale

1. Install Tailscale from [tailscale.com/download](https://tailscale.com/download) on your Mac and from the App Store on your iPhone.
2. Sign in to the same private tailnet on both devices and enable the VPN.
3. In the Tailscale app on your Mac, find the Mac's Tailscale IPv4 address, typically in the `100.64.0.0/10` range. If the Tailscale CLI is available, `tailscale ip -4` prints it.
4. Confirm the Mac and iPhone are authorized to communicate under your tailnet access policy. Do not share the Mac with untrusted devices.

Do not use the ISP WAN address, public IP, or ordinary Wi-Fi address in the Tailscale setup.

### Step 2 — Generate HTTPS certificates and start VCloud

Stop any existing VCloud process with Control+C first. Use your actual Mac Tailscale IP instead of the illustrative address in the following commands:

```bash
cd ~/Downloads/VCloud-v1
TS_IP=100.64.10.20

./make-tls.sh "$TS_IP" "$HOME/.vcloud/tls-tailscale"

python3 server.py serve --listen "$TS_IP" \
  --cert "$HOME/.vcloud/tls-tailscale/server.crt" \
  --key "$HOME/.vcloud/tls-tailscale/server.key"
```

Adjust the `cd` path for your extracted or cloned project.

The certificate helper creates a private local CA and a server certificate for the specified IPv4 address. Run the helper **once** per certificate directory. If certificates already exist for the correct IP and are still valid, skip that command and reuse the existing files. The server binds specifically to the Tailscale IPv4 address, rather than exposing every network interface.

Do not use `--private-http` with Tailscale's shared-address range; use the HTTPS configuration shown here.

### Install the certificate on your iPhone

For the Tailscale setup, transfer **only** the public CA certificate located at:

```text
~/.vcloud/tls-tailscale/VCloud-CA.cer
```

To find it in Finder, press Command+Shift+G and enter the certificate directory. AirDrop the certificate to your own iPhone.

1. Install the downloaded profile from Settings (Profile Downloaded, or General > VPN & Device Management).
2. Go to **Settings > General > About > Certificate Trust Settings**.
3. Enable full trust for the VCloud Local CA you just created.
4. Verify the certificate is yours and that you are using the IP it was created for. If the browser still warns you, stop and diagnose the problem rather than bypassing it.

**Important:** A manually trusted root CA can issue certificates for other sites. Guard its private key carefully; store the CA key securely offline after generation. Never transfer `ca.key`, `server.key`, or the whole TLS directory to the phone. Remove the trusted CA profile when no longer needed.

Reference: [Apple's certificate trust instructions](https://support.apple.com/en-us/102390).

### Step 3 — Test outside your home

1. Keep Tailscale and VCloud running on the Mac.
2. Turn off Wi-Fi on the iPhone, leaving mobile data and Tailscale enabled.
3. In Safari, open `https://100.64.10.20:8787/`, replacing the example address with the Mac's actual Tailscale IPv4.
4. Sign in with your VCloud account; try a test upload, download, and preview.

### Step 4 — Next time you start VCloud

Connect Tailscale first, then start VCloud with the same listen IP and certificate paths from Step 2; no initialization or certificate generation is necessary while the certificate remains valid.

Keep the host awake, online, and the drive mounted. On macOS, an optional Terminal command `caffeinate -i` prevents idle sleep while it runs, but does not guarantee operation with the MacBook lid closed.

## 4. Experimental: build your own VPN with VNet

A VNet starter is included in `vnet/generate.py`. It generates standard WireGuard peer configurations, not custom native VPN apps or a Tailscale-like mesh control plane.

- **Direct:** reachable public home IPv4 and one UDP port forward.
- **Hub:** a publicly reachable Linux server you control; home devices connect outbound, so no home router change is required. A VPS may cost money.

See [VNet setup, key handling and hub configuration](docs/VNET.md). Configurations have automated structural tests using mock keys; live tunnels and firewall behavior have not been validated in this release.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Python missing or too old | Install Python 3.10+ and run `python3 --version`. |
| Login fails | Confirm the username created during initialization and the correct password. |
| `Address already in use` | Stop the previous VCloud process before restarting. |
| Cannot bind to Tailscale IP | Connect Tailscale on the host first and confirm that its actual IPv4 is assigned. |
| iPhone cannot reach VCloud | Check both VPN connections, access policy, host firewall, listen IP and port 8787. |
| Safari certificate warning | Check the matching IPv4 address, certificate expiry and trust for your own CA. Do not bypass warnings. |
| Certificate files already exist | Reuse valid certificates; for a changed IP/expired certificate, use a new private output directory, install the corresponding new CA, remove the old CA trust, and update the server paths. |
| Disk or file operation fails | Check whether the disk is mounted read/write and that the server process has permission. Safely reconnect and restart if the disk was removed. |
| Upload/rename unsupported | The disk filesystem must support atomic exclusive rename. Try an existing supported filesystem with a test folder; do not format your existing disk. |
| Video won't play | Browser codec support varies. Download the original file; V1 does not transcode. |
| Slow transfers | Home upload speed, mobile reception and relay/hub bandwidth can limit throughput. |

## Security and limitations

- Share a dedicated folder, ideally through a normal user account with minimal permissions. Keep independent backups. Local users/programs with access to the shared tree, including existing hard links, must be trusted.
- Never expose the VCloud web port directly to the public internet. Do not open SMB or disable your router firewall. V1 uses Python's basic HTTP server and has not been independently security audited.
- HTTPS is recommended for all non-loopback access. Keep the VPN limited to authorized devices and use a strong unique password.
- VCloud has no built-in third-party telemetry. With Tailscale, coordination metadata and possible encrypted relay traffic use Tailscale infrastructure; with VNet hub mode, HTTPS protects file contents against observation of inner VPN traffic at the hub.
- V1 is single-user with no 2FA, automatic sync, version history, public share links, resumable uploads or native mobile app.
- Delete operations permanently remove files and empty folders only; there is no trash. Interrupted uploads may leave a hidden temporary file after forced shutdown.
- Files are transferred in bounded chunks. Default upload limit: 20 GiB per file; adjust with `serve --max-upload-gb 50`, for example. Displayed storage capacity describes the whole filesystem, not a separate quota.
- Hidden files, symlinks and mounted subdirectories on a different filesystem are excluded.
- Sessions expire after 12 hours; logout invalidates the session, and a server restart ends active sessions.
- There is no password reset interface. To reset, stop the server, move `~/.vcloud/config.json` to a protected backup outside the shared folder, then initialize again using the original shared root. Do not delete the shared folder.
- Server certificates expire after 365 days. Renew before expiry. Keep all private keys, state and generated VPN configurations outside Git and the shared folder.

See [SECURITY.md](SECURITY.md) before publishing or reporting a security issue.

## Repository structure

```text
VCloud-v1/
├── README.md
├── SECURITY.md
├── .gitignore
├── server.py            # Python file server and API
├── start.command        # macOS local launcher
├── make-tls.sh          # local TLS certificate helper
├── web/                 # HTML, CSS, JavaScript client
├── vnet/generate.py     # experimental WireGuard generator
├── docs/
│   ├── VNET.md          # optional independent VPN setup
│   └── PUBLISHING.md    # GitHub publishing guide
└── tests/               # automated API and VNet tests
```

## Run tests

From the project directory:

```bash
python3 -m unittest discover -s tests -v
```

The automated suite covers authentication, logout, path and origin checks, file operations, interrupted uploads, upload limits, media ranges and WireGuard configuration formatting. HTTPS trust and secure session cookies were checked separately in the original V1 development tests. JavaScript syntax was also checked. The mobile HTTPS/Tailscale route was manually verified on a real Mac and iPhone; no complete browser compatibility matrix or independent security audit is claimed.

## Publish to GitHub

See [step-by-step GitHub publishing instructions](docs/PUBLISHING.md). Publish only the source code — never include real files from your shared disk, private certificates, keys, password configuration or WireGuard profiles.

## License

A license has not yet been selected. The repository owner should add an appropriate license before describing the project as open source or granting others permission to reuse and distribute it.
