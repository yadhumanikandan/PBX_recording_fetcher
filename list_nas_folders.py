import smbclient

NAS_IP = "192.168.0.5"
USERNAME = "RTCR002"
PASSWORD = "Taamul@876"

# Try different domain/workgroup combinations
AUTH_COMBOS = [
    {"username": USERNAME, "password": PASSWORD},
    {"username": f"WORKGROUP\\{USERNAME}", "password": PASSWORD},
    {"username": f"{NAS_IP}\\{USERNAME}", "password": PASSWORD},
    {"username": f"NAS\\{USERNAME}", "password": PASSWORD},
]

SHARE = "YEASTARP570"
TARGET_SUBPATH = "recording"


def try_list(path, **auth):
    try:
        smbclient.reset_connection_cache()
        smbclient.register_session(NAS_IP, **auth)
        entries = list(smbclient.scandir(path))
        return entries, None
    except Exception as e:
        return None, str(e)


def main():
    full_path = f"\\\\{NAS_IP}\\{SHARE}\\{TARGET_SUBPATH}"
    share_path = f"\\\\{NAS_IP}\\{SHARE}"

    for auth in AUTH_COMBOS:
        label = auth["username"]
        print(f"Trying auth: {label} ...")

        # Try full target path first
        entries, err = try_list(full_path, **auth)
        if entries is not None:
            folders = sorted([e.name for e in entries if e.is_dir()])
            print(f"\nSuccess! Folders in YEASTARP570/recording ({len(folders)} found):")
            for f in folders:
                print(f"  {f}")
            return

        # If access denied on full path, try share root
        entries2, err2 = try_list(share_path, **auth)
        if entries2 is not None:
            print(f"  Reached share root. Contents:")
            for e in sorted(entries2, key=lambda x: x.name):
                print(f"    {'[DIR] ' if e.is_dir() else '[FILE]'}{e.name}")
            # Now try to descend into recording
            entries3, err3 = try_list(full_path, **auth)
            if entries3 is not None:
                folders = sorted([e.name for e in entries3 if e.is_dir()])
                print(f"\nFolders in YEASTARP570/recording ({len(folders)} found):")
                for f in folders:
                    print(f"  {f}")
                return
            else:
                print(f"  Could not access recording subfolder: {err3}")
            return

        print(f"  Failed: {err}")

    print("\nAll auth attempts failed. Possible causes:")
    print("  - Wrong username/password")
    print("  - User does not have permission for this share")
    print("  - NAS requires different authentication (e.g., SSH/SFTP, WebDAV)")


if __name__ == "__main__":
    main()
