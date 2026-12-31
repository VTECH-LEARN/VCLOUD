# Publish VCloud V1 to GitHub

These steps are for a new repository containing this clean source package. If you already have a repository with history, do not reinitialize it or force-push over existing commits.

## 1. Prepare an empty repository

1. Sign in to [GitHub](https://github.com/).
2. Choose **New repository**.
3. Name it `VCloud` (or your preferred available name).
4. Suggested description: **Self-hosted personal cloud storage for Mac and Linux, with private access over Tailscale or WireGuard.**
5. Choose Private initially while reviewing the code, or Public if you intend to publish immediately.
6. Leave GitHub's README, .gitignore and license initialization options unchecked because this package already supplies documentation and ignore rules. No license has been selected for V1.

## 2. Extract and review the source

Download and extract the GitHub-ready ZIP. Put the extracted directory in a new location so it is not confused with your running VCloud installation.

In Terminal, change to the directory containing `server.py` and `README.md` (adjust this path to wherever you extracted it):

```bash
cd ~/Downloads/VCloud-v1
git --version
ls -la
```

Git must be installed. macOS may prompt to install Command Line Tools.

The package contains only source, documentation and tests. **Do not copy your home directory, external disk, personal configuration or generated TLS/VPN files into it.** All real storage and keys should remain on your own machine outside Git.

## 3. Initialize Git and inspect the staged files

```bash
git init
git branch -M main
git add .
git status --short
git diff --cached --stat
git diff --cached
```

Inspect the staged contents before committing. Confirm the list contains only the expected app source, documentation, tests and .gitignore. If you find secrets, unstage/remove the sensitive files before proceeding. Ignore rules do not protect files already tracked.

```bash
git commit -m "Initial VCloud v1.0.0 release"
```

If Git requests your identity, configure your own Git username and commit email first. You can use the GitHub-provided no-reply email if you want to avoid exposing your personal email on public commits.

## 4. Connect to GitHub and push

Replace `YOUR-USERNAME` and the repository name with the values from your new empty GitHub repository:

```bash
git remote add origin https://github.com/YOUR-USERNAME/VCloud.git
git push -u origin main
```

Authenticate to GitHub when prompted using an approved GitHub authentication method (e.g. GitHub CLI or a credential manager). Do not paste tokens into tracked files or the repository URL.

Refresh the repository page. Confirm README.md appears, with source files at the repository root and the `docs`, `tests`, `vnet` and `web` folders present. Optional: create a release named VCloud v1.0.0 using tag `v1.0.0`.

## 5. Review before making public

- [ ] No passwords, password hashes, TLS private keys, WireGuard configs, real IP addresses or personal file contents appear in Git.
- [ ] README installation commands match the code.
- [ ] Automated tests pass.
- [ ] Repository visibility is intentional.
- [ ] A license is chosen and added if you want to permit reuse under open-source terms.

Publishing source does not itself create a hosted cloud server: GitHub hosts the code, while VCloud runs on your local machine. GitHub Pages is not a substitute for the Python backend.

Official reference: [Adding locally hosted code to GitHub](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github).
