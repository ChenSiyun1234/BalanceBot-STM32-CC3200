"""I boot unmodified ELFs and check the hardware paths used by each build."""
import os
from pathlib import Path
import shutil

import pytest

from run import BOOTS, CASES, boot


@pytest.mark.skipif(not shutil.which(os.environ.get("RENODE", "renode")),
                    reason="I need Renode 1.17.1 on PATH or in RENODE")
@pytest.mark.parametrize("case", BOOTS)
def test_boot(case, tmp_path):
    out = Path(os.environ.get("EMU_OUT", tmp_path)) / case
    d = boot(case, out)
    assert not d["errors"], d["errors"]
    if case == "module":
        assert not d["firmware"]["xSchedulerRunning"]   # it waits for the power switch
        assert d["firmware"]["bt_rate"] == 1152         # and will start at 115200 baud
        return
    if case == "usb":
        assert not d["frames"] and not any(d["drivers"].get(part) for part in CASES[case])
    elif "can" in CASES[case]:
        assert any(f["id"] == 0x202 and len(f["data"]) == 16 for f in d["frames"])
    if "icm42688" not in CASES[case]:
        assert d["events"]["mpu"] and not d["drivers"]["mpu6050"]   # no model: it retries, then carries on
    if case == "all":
        assert d["events"]["erase"] and d["events"]["program"]
