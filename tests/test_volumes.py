"""Finding where data can live, from what lsblk and findmnt print."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "deploy" / "gui"))
import volumes

GB = 1024 ** 3
LSBLK = json.dumps({"blockdevices": [
    {"name": "loop0", "type": "loop", "size": 1, "mountpoint": "/snap/x"},
    {"name": "sda", "type": "disk", "size": 60 * GB, "children": [
        {"name": "sda1", "type": "part", "size": 59 * GB, "fstype": "ext4", "mountpoint": "/"},
        {"name": "sda15", "type": "part", "size": GB, "fstype": "vfat", "mountpoint": None}]},
    {"name": "sdd", "type": "disk", "size": 5 * GB, "fstype": None, "mountpoint": None},
    {"name": "sdc", "type": "disk", "size": 20 * GB, "fstype": "ext4", "uuid": "u-c",
     "mountpoint": None},
    {"name": "sdb", "type": "disk", "size": 100 * GB, "fstype": "ext4", "uuid": "u-b",
     "mountpoint": "/media/volume/salmon"},
    {"name": "sde", "type": "disk", "size": GB, "fstype": "ext4", "mountpoint": "/mnt/system"},
]})
FINDMNT = json.dumps({"filesystems": [
    {"target": "/", "children": [
        {"target": "/media/volume/salmon", "size": 98 * GB, "avail": 40 * GB}]}]})


class Discover(unittest.TestCase):
    def test_order_and_kinds(self):
        found = volumes.discover_locations(LSBLK, FINDMNT, home="/")
        self.assertEqual([(x.kind, x.device) for x in found],
                         [("volume", "/dev/sdb"), ("unmounted", "/dev/sdc"),
                          ("unformatted", "/dev/sdd"), ("home", "")])
        volume = found[0]
        self.assertEqual((volume.path, volume.uuid), ("/media/volume/salmon", "u-b"))
        self.assertEqual(volume.avail_bytes, 40 * GB)
        self.assertEqual([x.is_usable for x in found], [True, False, False, True])

    def test_newer_lsblk_lists_mountpoints(self):
        text = json.dumps({"blockdevices": [
            {"name": "sdb", "type": "disk", "size": GB, "fstype": "ext4",
             "mountpoints": ["/media/volume/v"]}]})
        self.assertEqual(volumes.discover_locations(text, "", home="/")[0].path, "/media/volume/v")

    def test_no_or_broken_output_leaves_home(self):
        for text in ("", "not json", "{}"):
            with self.subTest(text):
                self.assertEqual([x.kind for x in volumes.discover_locations(text, text, home="/")],
                                 ["home"])


if __name__ == "__main__":
    unittest.main()
