# Security

VCloud v1.0.0 is experimental personal-use software. It has not been independently audited and must not be exposed directly to the public internet.

## Safe deployment

- Bind to loopback for local testing, or the specific private LAN/VPN IPv4 address for HTTPS.
- Use a dedicated shared directory with minimum filesystem permissions, and maintain a separate backup.
- Use unique strong credentials and restrict VPN access to your authorized devices.
- Keep configuration and credentials outside the repository and shared directory.
- Keep Python, the host OS and VPN software updated.
- Transfer only the public CA certificate to authorized clients. Protect the server private key and keep the CA private key offline after issuing the server certificate. Remove obsolete root CA trust from clients.

## Sensitive files

Never commit VCloud state (including config.json), TLS outputs, private keys, WireGuard profiles, personal files, backups, access tokens, or logs containing personal information. The included .gitignore is a convenience, not a security boundary: it does not prevent adding already-tracked files or files with unexpected names.

If secrets are exposed, revoke or rotate the affected credentials/keys, remove obsolete CA trust, and follow [GitHub's sensitive-data removal guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). Simply deleting a file in a later commit does not remove it from Git history.

## Reporting issues

Contact the repository maintainer privately about suspected security vulnerabilities. Do not include private keys, passwords, actual user IPs, local file contents, or other personal data in reports. A dedicated reporting contact may be added by the maintainer; no formal security support or response-time commitment is currently provided.
