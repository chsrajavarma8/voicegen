"""Check that every DLL the packaged app needs is either shipped with it or part of Windows 10/11 itself.

A clean Windows PC may not have the Visual C++ runtime installed, so msvcp140.dll / vcruntime140*.dll must be
bundled. Usage:  .venv\\Scripts\\python scripts\\check_dlls.py desktop\\release\\win-unpacked
"""

from __future__ import annotations

import sys
from pathlib import Path

import pefile

# DLLs that ship with every Windows 10/11 installation (plus the API-set forwarders, which the loader resolves).
WINDOWS = {
    "kernel32.dll",
    "user32.dll",
    "gdi32.dll",
    "advapi32.dll",
    "shell32.dll",
    "ole32.dll",
    "oleaut32.dll",
    "ws2_32.dll",
    "msvcrt.dll",
    "ntdll.dll",
    "comctl32.dll",
    "comdlg32.dll",
    "crypt32.dll",
    "secur32.dll",
    "shlwapi.dll",
    "version.dll",
    "winmm.dll",
    "iphlpapi.dll",
    "dbghelp.dll",
    "psapi.dll",
    "setupapi.dll",
    "bcrypt.dll",
    "ncrypt.dll",
    "rpcrt4.dll",
    "userenv.dll",
    "wtsapi32.dll",
    "dwmapi.dll",
    "uxtheme.dll",
    "imm32.dll",
    "winhttp.dll",
    "wininet.dll",
    "netapi32.dll",
    "powrprof.dll",
    "dxgi.dll",
    "d3d11.dll",
    "d3d9.dll",
    "d3d12.dll",
    "dwrite.dll",
    "usp10.dll",
    "hid.dll",
    "cfgmgr32.dll",
    "mswsock.dll",
    "ucrtbase.dll",
    "dnsapi.dll",
    "wintrust.dll",
    "propsys.dll",
    "mf.dll",
    "mfplat.dll",
    "mfreadwrite.dll",
    "dbgeng.dll",
    "credui.dll",
    "dhcpcsvc.dll",
    "esent.dll",
    "oleacc.dll",
    "uiautomationcore.dll",
    "msimg32.dll",
    "winspool.drv",
    "shcore.dll",
    "dcomp.dll",
    "wevtapi.dll",
    "authz.dll",
    "mpr.dll",
    "netutils.dll",
    "srvcli.dll",
    "wldap32.dll",
    "kernelbase.dll",
    "normaliz.dll",
    "msi.dll",
    "msdmo.dll",
    "dsound.dll",
    "avrt.dll",
    "mmdevapi.dll",
    "ksuser.dll",
    "d2d1.dll",
    "wer.dll",
    "dwmcore.dll",
    "opengl32.dll",
    "glu32.dll",
    "sspicli.dll",
    "cryptbase.dll",
    "api-ms-win-core-synch-l1-2-0.dll",
    "ntmarta.dll",
    "virtdisk.dll",
    "fwpuclnt.dll",
    "pdh.dll",
    "comsvcs.dll",
    "dxcore.dll",
    "dinput8.dll",
    "xinput1_4.dll",
    "winusb.dll",
    "bluetoothapis.dll",
    "wlanapi.dll",
    "mscms.dll",
    "msvfw32.dll",
    "avicap32.dll",
    "bcryptprimitives.dll",
    "combase.dll",
    "bthprops.cpl",
    "cryptui.dll",
    "tbs.dll",
    "urlmon.dll",
}
# Optional: loaded only if present (numba picks its TBB threading layer only when TBB is installed).
OPTIONAL = {"tbb12.dll"}


def main(root: Path) -> int:
    files = [p for p in root.rglob("*") if p.suffix.lower() in (".dll", ".pyd", ".exe", ".node")]
    shipped = {p.name.lower() for p in files}
    missing: dict[str, set[str]] = {}
    for f in files:
        try:
            pe = pefile.PE(str(f), fast_load=True)
            pe.parse_data_directories(
                directories=[
                    pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                    pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
                ]
            )
        except pefile.PEFormatError:
            continue
        entries = list(getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])) + list(
            getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])
        )
        for e in entries:
            name = e.dll.decode(errors="replace").lower()
            if name in shipped or name in WINDOWS or name in OPTIONAL or name.startswith(("api-ms-win-", "ext-ms-")):
                continue
            missing.setdefault(name, set()).add(str(f.relative_to(root)))
        pe.close()
    print(f"{len(files)} binaries checked in {root}")
    for name, users in sorted(missing.items()):
        print(f"  not shipped and not part of Windows: {name}  (needed by {', '.join(sorted(users)[:3])})")
    vc = sorted(n for n in shipped if n.startswith(("msvcp140", "vcruntime140", "vcomp140", "concrt140")))
    print("Visual C++ runtime files shipped:", ", ".join(vc) or "none")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "desktop/release/win-unpacked")))
