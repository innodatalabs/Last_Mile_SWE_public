#!/usr/bin/env bash
# Run this task's graded test suite. The repo lives at /app, pinned to base_commit.
# -rA is required: the parser reads pytest's short-test-summary block.
#
# NOT `set -e`. pytest exits non-zero whenever anything fails or a module
# cannot be collected, which is the normal case for the feature-absent state.
set -uo pipefail

cd /app

PY=/app/.venv/bin/python
[ -x "$PY" ] || PY="$(command -v python)"

ALL=(
  "tests/parley/test_asking.py"
  "tests/parley/test_pieces.py"
  "tests/parley/test_reach.py"
  "tests/parley/test_reports.py"
  "tests/parley/test_settling.py"
  "tests/parley/test_wire.py"
  "tests/test_abort_interrupt.py"
  "tests/test_arguments.py"
  "tests/test_basic.py"
  "tests/test_chain.py"
  "tests/test_command_decorators.py"
  "tests/test_commands.py"
  "tests/test_compat.py"
  "tests/test_context.py"
  "tests/test_custom_classes.py"
  "tests/test_defaults.py"
  "tests/test_deprecations.py"
  "tests/test_exceptions/test_FileError.py"
  "tests/test_formatting.py"
  "tests/test_imports.py"
  "tests/test_info_dict.py"
  "tests/test_normalization.py"
  "tests/test_options.py"
  "tests/test_parser.py"
  "tests/test_shell_completion.py"
  "tests/test_stream_lifecycle.py"
  "tests/test_termui.py"
  "tests/test_testing.py"
  "tests/test_types/test_Choice.py"
  "tests/test_types/test_File.py"
  "tests/test_types/test_FloatRange.py"
  "tests/test_types/test_FuncParamType.py"
  "tests/test_types/test_IntRange.py"
  "tests/test_types/test_ParamType.py"
  "tests/test_types/test_Path.py"
  "tests/test_types/test_convert_type.py"
  "tests/test_utils/test_KeepOpenFile.py"
  "tests/test_utils/test_LazyFile.py"
  "tests/test_utils/test__detect_program_name.py"
  "tests/test_utils/test__expand_args.py"
  "tests/test_utils/test_confirm.py"
  "tests/test_utils/test_echo.py"
  "tests/test_utils/test_echo_via_pager.py"
  "tests/test_utils/test_format_filename.py"
  "tests/test_utils/test_make_default_short_help.py"
  "tests/test_utils/test_open_file.py"
  "tests/test_utils/test_prompt.py"
  "tests/test_utils/test_sentinel.py"
  "tests/test_utils/test_style.py"
)

# Hand pytest only the paths that exist. In the feature-absent state the
# fail-to-pass files are not there yet, and naming a missing path makes
# pytest abort before running ANYTHING -- including the pass-to-pass tests
# that ARE present, which reads as "P2P not green" when nothing ever ran.
PRESENT=()
for f in "${ALL[@]}"; do
  if [ -e "$f" ]; then PRESENT+=("$f"); fi
done

if [ "${#PRESENT[@]}" -eq 0 ]; then
  echo "no graded test files are present in this tree"
  exit 0
fi

"$PY" -m pytest "${PRESENT[@]}" -rA --tb=short -p no:cacheprovider --color=no --continue-on-collection-errors

# Always succeed: the verdict is the parser's to make, not the shell's.
exit 0
