import numpy as np
import pytest

from balancesim.fit import MOTOR, BODY, SPLIT, fit, nrmse, replay
from balancesim.logs import active, signals, synthetic


def test_synthetic_recovery():
    files, truth = synthetic()
    params = fit(*files)
    for name in MOTOR + BODY:
        assert params[name] == pytest.approx(truth[name], rel=0.1)
    data = active(files[1], False)
    errors = nrmse(replay(data, params)[:, SPLIT:], signals(data)[:, SPLIT:])
    assert np.all(errors < 0.2)
