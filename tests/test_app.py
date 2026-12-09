from streamlit.testing.v1 import AppTest
from pathlib import Path


def test_app_benchmark_run_and_stale_result_guard(monkeypatch):
    import numpy as np
    from src.data import Dataset
    rng = np.random.default_rng(42)
    expression = np.r_[rng.poisson([20, 2, 1, 3], (15, 4)), rng.poisson([1, 3, 20, 2], (15, 4))]
    dataset = Dataset("test", expression, np.c_[np.arange(30), np.zeros(30)]).validate()
    monkeypatch.setattr("src.data.load_dataset", lambda alias: dataset)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    assert not app.exception
    # Preparation is intentionally staged before representation selection and
    # clustering; the run button appears after the prepared view stack exists.
    app.button[0].click().run()
    assert not app.exception and not app.error
    app.button[1].click().run()
    assert not app.exception and not app.error
    assert app.success[0].value == "Clustering complete"
    app.number_input[0].set_value(3).run()
    assert not app.success
    assert any("Settings changed" in message.value for message in app.info)
    app.radio[0].set_value("Upload your own").run()
    assert not app.exception
    assert app.button[0].disabled
