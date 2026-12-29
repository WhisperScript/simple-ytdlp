#!/usr/bin/env python3
"""Writes what the package managers need to offer a release: the winget manifest (three YAML files) and the
Homebrew cask. The release workflow runs it and attaches the result as simple-ytdlp-package-manifests.zip:

    python packaging/make_manifests.py 3.2 OUT_DIR simple-ytdlp-setup.exe simple-ytdlp-macos.dmg simple-ytdlp-macos-intel.dmg

Publishing them is done by hand (see "Package managers" in docs/development.md): the winget files go into a pull request
to microsoft/winget-pkgs, the cask into a Homebrew tap.
"""
import hashlib
import sys
from pathlib import Path

REPO = "WhisperScript/simple-ytdlp"
PACKAGE = "WhisperScript.simple-ytdlp"
SCHEMA = "1.6.0"
SUMMARY = "Download videos and audio with yt-dlp - a simple window instead of the command line"


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def winget(version: str, setup_sha: str) -> dict:
    """File name -> content of the winget manifest of this version."""
    head = f"PackageIdentifier: {PACKAGE}\nPackageVersion: {version}\n"
    url = f"https://github.com/{REPO}/releases/download/v{version}/simple-ytdlp-setup.exe"
    return {
        f"{PACKAGE}.yaml":
            f"# yaml-language-server: $schema=https://aka.ms/winget-manifest.version.{SCHEMA}.schema.json\n{head}"
            f"DefaultLocale: en-US\nManifestType: version\nManifestVersion: {SCHEMA}\n",
        f"{PACKAGE}.installer.yaml":
            f"# yaml-language-server: $schema=https://aka.ms/winget-manifest.installer.{SCHEMA}.schema.json\n{head}"
            "InstallerType: inno\nScope: user\nUpgradeBehavior: install\n"
            "Installers:\n- Architecture: x64\n"
            f"  InstallerUrl: {url}\n  InstallerSha256: {setup_sha.upper()}\n"
            f"ManifestType: installer\nManifestVersion: {SCHEMA}\n",
        f"{PACKAGE}.locale.en-US.yaml":
            f"# yaml-language-server: $schema=https://aka.ms/winget-manifest.defaultLocale.{SCHEMA}.schema.json\n{head}"
            "PackageLocale: en-US\nPublisher: WhisperScript\n"
            f"PublisherUrl: https://github.com/{REPO}\nPublisherSupportUrl: https://github.com/{REPO}/issues\n"
            f"PackageName: simple-ytdlp\nPackageUrl: https://github.com/{REPO}\n"
            f"License: MIT\nLicenseUrl: https://github.com/{REPO}/blob/main/LICENSE\n"
            f"ShortDescription: {SUMMARY}\nTags:\n- yt-dlp\n- video\n- download\n- youtube\n"
            f"ReleaseNotesUrl: https://github.com/{REPO}/releases/tag/v{version}\n"
            f"ManifestType: defaultLocale\nManifestVersion: {SCHEMA}\n",
    }


def cask(version: str, arm_sha: str, intel_sha: str) -> str:
    return f'''cask "simple-ytdlp" do
  version "{version}"

  on_arm do
    sha256 "{arm_sha}"
    url "https://github.com/{REPO}/releases/download/v#{{version}}/simple-ytdlp-macos.dmg"
  end
  on_intel do
    sha256 "{intel_sha}"
    url "https://github.com/{REPO}/releases/download/v#{{version}}/simple-ytdlp-macos-intel.dmg"
  end

  name "simple-ytdlp"
  desc "{SUMMARY}"
  homepage "https://github.com/{REPO}"

  auto_updates true

  app "simple-ytdlp.app"

  zap trash: [
    "~/Library/Application Support/simple-ytdlp",
    "~/Library/LaunchAgents/com.whisperscript.simple-ytdlp.plist",
  ]

  caveats <<~EOS
    simple-ytdlp is not signed with an Apple developer certificate. Install it with
      brew install --cask --no-quarantine simple-ytdlp
    or allow it once under System Settings > Privacy & Security.
  EOS
end
'''


def main(argv: list) -> int:
    if len(argv) != 5:
        print(__doc__)
        return 2
    version, out, setup, arm, intel = argv
    out = Path(out)
    folder = out / "winget" / "manifests" / "w" / "WhisperScript" / "simple-ytdlp" / version
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in winget(version, sha256(setup)).items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    (out / "homebrew" / "Casks").mkdir(parents=True, exist_ok=True)
    (out / "homebrew" / "Casks" / "simple-ytdlp.rb").write_text(cask(version, sha256(arm), sha256(intel)),
                                                                encoding="utf-8", newline="\n")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        print(path.relative_to(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
