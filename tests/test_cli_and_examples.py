from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest

from corkboard.cli import DE_SCOPED_SUBCOMMANDS, main
from corkboard.diagnostics import ExitCode, Verdict
from corkboard.parser import parse_file

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_BOARD = REPO_ROOT / "examples" / "library-catalogue.cb"


class CliAndExamplesTests(unittest.TestCase):
    def test_example_board_parses_cleanly_via_api_and_cli(self) -> None:
        self.assertTrue(EXAMPLE_BOARD.is_file(), f"Missing example board: {EXAMPLE_BOARD}")
        res = parse_file(EXAMPLE_BOARD)
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        self.assertEqual(res.diagnostics, ())
        self.assertFalse(res.absence_claimable)
        assert res.board is not None
        self.assertEqual(res.board.id, "LibraryCatalogue")
        self.assertEqual(res.counts["terms"], 3)
        self.assertEqual(res.counts["pins"], 2)
        self.assertEqual(res.counts["relations"], 1)
        self.assertEqual(res.counts["strings"], 1)
        self.assertEqual(res.counts["cards"], 1)
        self.assertEqual(res.counts["questions"], 1)
        self.assertEqual(res.counts["declarations"], 9)

        out = io.StringIO()
        err = io.StringIO()
        code = main(["parse", str(EXAMPLE_BOARD), "--json"], stdout=out, stderr=err)
        self.assertEqual(code, int(ExitCode.CLEAN))
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["verdict"], "complete")
        self.assertEqual(payload["board_id"], "LibraryCatalogue")
        self.assertFalse(payload["absence_claimable"])
        self.assertEqual(payload["counts"], res.counts)
        self.assertEqual(payload["diagnostics"], [])

    def test_check_syntax_alias_matches_parse(self) -> None:
        out_parse = io.StringIO()
        out_alias = io.StringIO()
        code1 = main(["parse", str(EXAMPLE_BOARD), "--json"], stdout=out_parse, stderr=io.StringIO())
        code2 = main(["check-syntax", str(EXAMPLE_BOARD), "--json"], stdout=out_alias, stderr=io.StringIO())
        self.assertEqual(code1, code2)
        self.assertEqual(json.loads(out_parse.getvalue()), json.loads(out_alias.getvalue()))

    def test_cli_exit_codes_for_unknown_and_blocked_boards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_unknown = Path(tmp) / "empty_board.cb"
            p_unknown.write_text('board Empty version "0.1" {}\n', encoding="utf-8")
            out_u = io.StringIO()
            code_u = main(["parse", str(p_unknown), "--json"], stdout=out_u, stderr=io.StringIO())
            self.assertEqual(code_u, int(ExitCode.PARTIAL_OR_UNKNOWN))
            payload_u = json.loads(out_u.getvalue())
            self.assertEqual(payload_u["verdict"], "unknown")
            self.assertEqual(payload_u["counts"]["declarations"], 0)
            self.assertFalse(payload_u["absence_claimable"])

            p_blocked = Path(tmp) / "broken.cb"
            p_blocked.write_text('board Broken version "0.1" { rule r {} }\n', encoding="utf-8")
            out_b = io.StringIO()
            code_b = main(["parse", str(p_blocked), "--json"], stdout=out_b, stderr=io.StringIO())
            self.assertEqual(code_b, int(ExitCode.BLOCKED))
            payload_b = json.loads(out_b.getvalue())
            self.assertEqual(payload_b["verdict"], "blocked")
            self.assertEqual(payload_b["diagnostics"][0]["code"], "E_UNIMPLEMENTED_CONSTRUCT")

    def test_cli_is_read_only_unless_output_flag_provided(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            board_path = tmp_dir / "b.cb"
            board_path.write_text('board B version "0.1" { term W { differentia: "d" } }\n', encoding="utf-8")
            before = set(tmp_dir.iterdir())
            code = main(["parse", str(board_path)], stdout=io.StringIO(), stderr=io.StringIO())
            self.assertEqual(code, int(ExitCode.CLEAN))
            self.assertEqual(set(tmp_dir.iterdir()), before)

            out_file = tmp_dir / "report.json"
            code2 = main(
                ["parse", str(board_path), "--json", "--output", str(out_file)],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )
            self.assertEqual(code2, int(ExitCode.CLEAN))
            self.assertTrue(out_file.is_file())
            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["verdict"], "complete")

    def test_cli_rejects_descoped_subcommands_and_weakening_flags(self) -> None:
        for sub in DE_SCOPED_SUBCOMMANDS:
            with self.subTest(sub=sub):
                err = io.StringIO()
                code = main([sub, str(EXAMPLE_BOARD)], stdout=io.StringIO(), stderr=err)
                self.assertEqual(code, int(ExitCode.USAGE_ERROR))
                self.assertIn("not yet implemented", err.getvalue().lower())

        for flag in ("--allow-unknown", "--skip-bounds", "--trust-labels", "--force-complete"):
            with self.subTest(flag=flag):
                err = io.StringIO()
                code = main(["parse", str(EXAMPLE_BOARD), flag], stdout=io.StringIO(), stderr=err)
                self.assertEqual(code, int(ExitCode.USAGE_ERROR))

    def test_readme_status_honestly_states_pre_alpha_and_descoped_surfaces(self) -> None:
        root_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("PRE-ALPHA", root_readme)
        lower_root = root_readme.lower()
        for unwired in ("validator", "formatter", "hashing", "model-import seam"):
            self.assertIn(unwired, lower_root)
        self.assertIn("not yet implemented", lower_root)

        for rel in (
            "docs/design/README.md",
            "grammar/README.md",
            "examples/README.md",
            "src/corkboard/README.md",
            "tests/README.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(readme=rel):
                self.assertIn("Pre-alpha", text)
                self.assertNotIn("Status: placeholder only", text)
                self.assertNotIn("There is no grammar yet", text)
                self.assertNotIn("Placeholder for", text)

    def test_cli_rejects_output_smuggling_duplicates_extra_help_args_and_io_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # --output followed by flag-like token must be rejected, not write a file named "--json"
            err = io.StringIO()
            code = main(["parse", str(EXAMPLE_BOARD), "--output", "--json"], stdout=io.StringIO(), stderr=err)
            self.assertEqual(code, int(ExitCode.USAGE_ERROR))
            self.assertFalse((REPO_ROOT / "--json").exists())

            # Duplicate --output must be rejected (never silent last-wins)
            out_a = tmp_dir / "a.json"
            out_b = tmp_dir / "b.json"
            code_dup = main(
                ["parse", str(EXAMPLE_BOARD), "--output", str(out_a), "--output", str(out_b)],
                stdout=io.StringIO(),
                stderr=io.StringIO(),
            )
            self.assertEqual(code_dup, int(ExitCode.USAGE_ERROR))
            self.assertFalse(out_a.exists())
            self.assertFalse(out_b.exists())

            # --help with trailing garbage must fail with USAGE_ERROR
            code_help = main(["--help", "garbage"], stdout=io.StringIO(), stderr=io.StringIO())
            self.assertEqual(code_help, int(ExitCode.USAGE_ERROR))

            # Missing input file (I/O error) returns USAGE_ERROR (4) per exit-code contract
            missing = tmp_dir / "does_not_exist.cb"
            code_io = main(["parse", str(missing), "--json"], stdout=io.StringIO(), stderr=io.StringIO())
            self.assertEqual(code_io, int(ExitCode.USAGE_ERROR))


if __name__ == "__main__":
    unittest.main()
