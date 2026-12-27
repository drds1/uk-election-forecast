import numpy as np
import pandas as pd
import pytest

from ukge.backtest import national_inputs, previous_of, truth_inputs
from ukge.config import ELECTION_DATES, NATIONS, PAIRS, PARTIES
from ukge.features import nation_shares
from ukge.hier import PartyModel
from ukge.national import average_at, draw_shares, error_history, load_national, load_polls
from ukge.simulate import simulate, train, training_blocks


def test_draws_are_shares_with_the_intended_spread():
    p = np.array([.4, .3, .2, .1])
    x = draw_shares(p, np.full(40000, .05), 40000, np.random.default_rng(0))
    assert np.allclose(x.sum(1), 1)
    assert np.allclose(x.mean(0), p, atol=.002)
    assert np.allclose(x.std(0), .05 * np.sqrt(p * (1 - p)), rtol=.12)


def test_no_future_elections_in_training():
    order = [b for _, b in PAIRS]
    for target in ["2010", "2019"]:
        used = [b["election"] for b in training_blocks("Lab", target, True)]
        assert used and all(order.index(e) < order.index(target) for e in used)


def test_error_model_only_sees_the_past():
    h = error_history(load_polls(), load_national(), before="2015-05-07")
    assert "2010" in set(h.election) and not {"2015", "2017", "2019", "2024"} & set(h.election)


def test_poll_average_ignores_later_polls():
    p = load_polls()
    d = pd.Timestamp("2019-11-01")
    pd.testing.assert_series_equal(average_at(p, d), average_at(p[p.end <= d], d))


@pytest.mark.parametrize("election", ["2010", "2019"])
def test_backtest_inputs_ignore_results_and_polls_from_polling_day_on(election):
    """Scramble everything dated on or after the election: nothing the backtest is given may change."""
    polls, nat = load_polls(), load_national()
    day = pd.Timestamp(ELECTION_DATES[election])
    polls2, nat2 = polls.copy(), nat.copy()
    late_polls, late_results = polls2.end >= day, nat2.date >= day
    assert late_polls.any() and late_results.any()
    polls2.loc[late_polls, ["Con", "Lab"]] = [5.0, 80.0]
    nat2.loc[late_results, ["Con", "Lab"]] = [.05, .80]

    def inputs(p, n):
        return national_inputs(previous_of(election), election, day, p, n, 50, np.random.default_rng(0))
    draws, G, gb, err = inputs(polls, nat)
    draws2, G2, gb2, err2 = inputs(polls2, nat2)
    assert err == err2
    pd.testing.assert_series_equal(gb, gb2)
    np.testing.assert_array_equal(G, G2)
    for n in NATIONS:
        np.testing.assert_array_equal(draws[n], draws2[n])


def test_sampler_recovers_a_known_effect():
    rng = np.random.default_rng(1)
    blocks = []
    for e in range(4):
        F = np.zeros((600, 5))
        F[:, 2] = rng.random(600) < .5
        demo, region, c = rng.normal(size=(600, 11)), rng.integers(0, 11, 600), rng.normal(size=600) * .2
        z = .10 * F[:, 2] + .05 * demo[:, 0] + rng.normal(size=600) * .08
        blocks.append(dict(election=str(e), F=F, c=c, demo=demo, region=region, z=z))
    m = PartyModel(iters=500, burn=150).fit(blocks)
    assert abs(m.d["fixed"][:, 2].mean() - .10) < .02
    assert abs(m.d["B"][:, 0].mean() - .05) < .025
    assert abs(m.d["sigma"].mean() - .08) < .01


def test_seats_add_up_to_national_shares():
    models = train("2017", True, iters=450)
    dr, G = truth_inputs("2017", 50)
    sim = simulate("2015", "2017", models, dr, G)
    ok = ~sim.seats.spk.to_numpy()
    for n in NATIONS:
        k = ok & (sim.seats.nation == n).to_numpy()
        w = sim.seats.valid.to_numpy()[k]
        got = np.einsum("dsp,s->p", sim.share[:, k], w / w.sum()) / 50
        assert np.abs(got - nation_shares(None, "2017")[0].loc[n].to_numpy()).max() < .012, n
    assert (sim.share[:, (sim.seats.nation != "Scotland").to_numpy(), PARTIES.index("SNP")] == 0).all()
