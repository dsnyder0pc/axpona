#!/usr/bin/env python3
"""Regression tests for extract_exhibits and group_exhibits_by_room.

Run with:
    python3 -m unittest -v
"""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_DIR = Path(__file__).resolve().parent
EXTRACT = str(REPO_DIR / "extract_exhibits")
GROUP = str(REPO_DIR / "group_exhibits_by_room")


SAMPLE_MHTML = (
    b"From: <Saved by Blink>\r\n"
    b"Subject: Exhibitors - AXPONA\r\n"
    b"MIME-Version: 1.0\r\n"
    b'Content-Type: multipart/related; boundary="----=_NextPart"\r\n'
    b"\r\n"
    b"------=_NextPart\r\n"
    b"Content-Type: text/html; charset=utf-8\r\n"
    b"Content-Transfer-Encoding: quoted-printable\r\n"
    b"\r\n"
    b"<html><body>\r\n"
    # Standard card with empty hidden companyname span and quoted-printable line wrap
    b'<div class=3D"uww_exh_list_grid_companynamealways">D&#39;Agostino, &amp; =\r\n'
    b"Caf=C3=A9</div>\r\n"
    b'<span class=3D"uww_exh_list_companyname" style=3D"display: none;"></span>\r\n'
    b'<div class=3D"uww_exh_list_boothNumber">Location: 1- Knowledge, 1620- Alexander</div>\r\n'
    # Exhibitor with unassigned (&nbsp;) booth — must be skipped without leaking name
    b'<div class=3D"uww_exh_list_grid_companynamealways">AudioQuest</div>\r\n'
    b'<span class=3D"uww_exh_list_companyname"></span>\r\n'
    b'<div class=3D"uww_exh_list_boothNumber">&nbsp;</div>\r\n'
    # Next exhibitor after unassigned one, using EG/EX prefixes and non-breaking space in name
    b'<div class=3D"uww_exh_list_grid_companynamealways">Upscale&nbsp;Audio</div>\r\n'
    b'<div class=3D"uww_exh_list_boothNumber">Booth: 1- Schaumburg H, EG8219, EX9100</div>\r\n'
    b"</body></html>\r\n"
    b"------=_NextPart--\r\n"
)


def run_cmd(cmd, input_bytes=None, cwd=None):
    return subprocess.run(
        [sys.executable, *cmd],
        input=input_bytes,
        capture_output=True,
        cwd=cwd,
        check=False,
    )


class TestExtractExhibits(unittest.TestCase):
    def test_mhtml_extraction_and_brands_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mhtml_path = Path(tmpdir) / "sample.mhtml"
            mhtml_path.write_bytes(SAMPLE_MHTML)

            proc = run_cmd([EXTRACT, str(mhtml_path)], cwd=tmpdir)
            self.assertEqual(proc.returncode, 0, proc.stderr.decode())

            lines = proc.stdout.decode("utf-8").splitlines()
            self.assertEqual(
                lines,
                [
                    "D'Agostino & Café\t1- Knowledge, 1620- Alexander",
                    "Upscale Audio\t1- Schaumburg H, EG8219, EX9100",
                ],
            )

            # brands.txt includes all non-empty exhibitors (sorted case-insensitively)
            brands_text = (Path(tmpdir) / "brands.txt").read_text(encoding="utf-8")
            self.assertIn("AudioQuest", brands_text)
            self.assertIn("D'Agostino & Café", brands_text)
            self.assertIn("Upscale Audio", brands_text)

    def test_plain_html_stdin(self):
        html = (
            '<div class="uww_exh_list_companyname" style="margin:0">MoFi Distribution</div>'
            '<div class="uww_exh_list_boothNumber">Location: 1- Schaumburg B, 334</div>'
        ).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmpdir:
            proc = run_cmd([EXTRACT], input_bytes=html, cwd=tmpdir)
            self.assertEqual(proc.returncode, 0, proc.stderr.decode())
            self.assertEqual(
                proc.stdout.decode("utf-8").strip(),
                "MoFi Distribution\t1- Schaumburg B, 334",
            )


class TestGroupExhibitsByRoom(unittest.TestCase):
    def test_floor_detection_sorting_and_same_floor_merging(self):
        tsv_in = "\n".join([
            "Company Name\tLocation",  # header row should be skipped
            "American Sound\t1615, 1620- Alexander",
            "Playback Distribution\t1- Adventure Hall, 634, 672",
            "Future Brand\t2- Sky Lounge, 1640- New Suite",
            "Legacy Brand\t8102, 9100, 1442- 1444",
            "Ear Gear Co\tEG8106",
            "Expo Co\tEX9104",
            "Car Audio Co\tC101, C204",
            "No Prefix Co\tClub Lounge",
        ]) + "\n"

        proc = run_cmd([GROUP], input_bytes=tsv_in.encode("utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        self.assertEqual(proc.stderr, b"")

        out = proc.stdout.decode("utf-8")
        expected = (
            "\n\t1st floor\n\n"
            "Adventure Hall\tPlayback Distribution\n"
            "C101\tCar Audio Co\n"
            "\n\tMezzanine\n\n"
            "C204\tCar Audio Co\n"
            "Sky Lounge\tFuture Brand\n"
            "\n\t6th floor\n\n"
            "634, 672\tPlayback Distribution\n"
            "\n\t14th floor\n\n"
            "1442, 1444\tLegacy Brand\n"
            "\n\t15th floor\n\n"
            "Club Lounge\tNo Prefix Co\n"
            "\n\t16th floor\n\n"
            "Alexander, 1615\tAmerican Sound\n"
            "New Suite\tFuture Brand\n"
            "\n\tEar Gear Exhibit\n\n"
            "EG8106\tEar Gear Co\n"
            "8102\tLegacy Brand\n"
            "\n\tExpo Hall\n\n"
            "EX9104\tExpo Co\n"
            "9100\tLegacy Brand\n"
        )
        self.assertEqual(out, expected)

    def test_optional_pipe_brands_column(self):
        tsv_in = "Quintessence Audio\t1- Connection, 1- Knowledge\tBrands - dCS|Wilson Audio\n"
        proc = run_cmd([GROUP], input_bytes=tsv_in.encode("utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "\n\t1st floor\n\nConnection, Knowledge\tQuintessence Audio, Wilson Audio, dCS\n",
        )

    def test_unknown_unprefixed_room_warns_without_crashing(self):
        tsv_in = "Mystery Co\tMystery Hall\n"
        proc = run_cmd([GROUP], input_bytes=tsv_in.encode("utf-8"))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("WARNING: Unrecognized room(s)", proc.stderr.decode("utf-8"))
        self.assertIn("Mystery Hall", proc.stderr.decode("utf-8"))
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "\n\tOther / Unassigned\n\nMystery Hall\tMystery Co\n",
        )


class TestEndToEndPipeline(unittest.TestCase):
    def test_mhtml_to_grouped_tsv(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mhtml_path = Path(tmpdir) / "sample.mhtml"
            mhtml_path.write_bytes(SAMPLE_MHTML)

            p1 = run_cmd([EXTRACT, str(mhtml_path)], cwd=tmpdir)
            self.assertEqual(p1.returncode, 0, p1.stderr.decode())

            p2 = run_cmd([GROUP], input_bytes=p1.stdout, cwd=tmpdir)
            self.assertEqual(p2.returncode, 0, p2.stderr.decode())

            expected = (
                "\n\t1st floor\n\n"
                "Knowledge\tD'Agostino & Café\n"
                "Schaumburg H\tUpscale Audio\n"
                "\n\t16th floor\n\n"
                "Alexander\tD'Agostino & Café\n"
                "\n\tEar Gear Exhibit\n\n"
                "EG8219\tUpscale Audio\n"
                "\n\tExpo Hall\n\n"
                "EX9100\tUpscale Audio\n"
            )
            self.assertEqual(p2.stdout.decode("utf-8"), expected)


if __name__ == "__main__":
    unittest.main()
