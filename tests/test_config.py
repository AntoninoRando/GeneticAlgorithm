"""Tests for the configuration layering of main.py.

Run from the repository root, after building the `scheduler` extension
(main.py imports it):

    python3 -m unittest discover -s tests -v

The rule under test: built-in defaults, then the JSON file named by -c, then
the flags TYPED on the command line.  A typed flag wins whatever its value.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.getcwd())

import main  # noqa: E402


class ConfigLayering(unittest.TestCase):
    def setUp(self):
        # A private configuration directory, so the tests do not depend on the
        # contents of runConfigurations/.
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config_dir = self._tmp.name
        self.write("lab", {
            "generations": 5000,
            "max_depth": 4,
            "clone_retries": 3,
            "terminal_weighting": True,
            "fixed_bounds": True,
            "collect_metrics": False,
            "metrics_prefix": "from_file",
            "someFutureKey": {"ignored": True},
        })

    def write(self, name, data):
        with open(os.path.join(self.config_dir, f"{name}.json"), "w") as f:
            json.dump(data, f)

    def resolve(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()):
            return main.resolve_config(list(argv), config_dir=self.config_dir)

    # ── defaults ────────────────────────────────────────────────────────────
    def test_no_arguments_gives_the_built_in_defaults(self):
        config, start_prompt = self.resolve()
        self.assertEqual(config, main.default_config())
        self.assertTrue(start_prompt)

    def test_every_option_maps_to_a_config_key(self):
        # dest == GAConfig key for every option, except the two that are not
        # settings of the run.  Guards against adding a flag that is parsed
        # and then silently dropped.
        keys = set(main.GAConfig.__annotations__)
        dests = {a.dest for a in main.parser._actions} - {"help", "config", "no_start_prompt"}
        self.assertEqual(dests - keys, set())

    def test_defaults_cover_every_config_key(self):
        self.assertEqual(set(main.default_config()), set(main.GAConfig.__annotations__))

    # ── file over defaults ──────────────────────────────────────────────────
    def test_file_overrides_defaults_and_ignores_unknown_keys(self):
        config, _ = self.resolve("-c", "lab")
        self.assertEqual(config["generations"], 5000)
        self.assertEqual(config["max_depth"], 4)
        self.assertTrue(config["terminal_weighting"])
        self.assertFalse(config["collect_metrics"])
        self.assertNotIn("someFutureKey", config)
        # Keys the file does not mention keep their default.
        self.assertEqual(config["population_size"], main.default_config()["population_size"])

    # ── typed flags over the file ───────────────────────────────────────────
    def test_typed_flag_equal_to_the_default_still_overrides_the_file(self):
        # The bug: 200 is the built-in default of --generations, so the old
        # code took "--generations 200" for "not given" and kept the file's 5000.
        self.assertEqual(main.default_config()["generations"], 200)
        config, _ = self.resolve("-c", "lab", "--generations", "200")
        self.assertEqual(config["generations"], 200)

    def test_typed_zero_and_empty_string_override_the_file(self):
        config, _ = self.resolve("-c", "lab", "--clone-retries", "0", "--metrics-prefix", "")
        self.assertEqual(config["clone_retries"], 0)
        self.assertEqual(config["metrics_prefix"], "")

    def test_typed_flag_different_from_the_default_overrides_the_file(self):
        config, _ = self.resolve("-c", "lab", "--generations", "10", "--population", "30")
        self.assertEqual(config["generations"], 10)
        self.assertEqual(config["population_size"], 30)
        self.assertEqual(config["max_depth"], 4)          # untouched file value

    def test_flag_order_does_not_matter(self):
        config, _ = self.resolve("--generations", "200", "-c", "lab")
        self.assertEqual(config["generations"], 200)

    # ── booleans ────────────────────────────────────────────────────────────
    def test_boolean_set_by_the_file_can_be_switched_off(self):
        config, _ = self.resolve("-c", "lab", "--no-terminal-weighting", "--no-fixed-bounds")
        self.assertFalse(config["terminal_weighting"])
        self.assertFalse(config["fixed_bounds"])

    def test_boolean_flags_still_switch_on(self):
        config, _ = self.resolve("--fixed-bounds", "--track-busy-until", "--save-snapshots")
        self.assertTrue(config["fixed_bounds"])
        self.assertTrue(config["track_busy_until"])
        self.assertTrue(config["save_snapshots"])
        self.assertFalse(config["terminal_weighting"])    # not typed: default

    def test_metrics_can_be_enabled_and_disabled_over_the_file(self):
        self.assertTrue(self.resolve("-c", "lab", "--enable-metrics")[0]["collect_metrics"])
        self.assertFalse(self.resolve("--disable-metrics")[0]["collect_metrics"])
        self.assertTrue(self.resolve()[0]["collect_metrics"])

    # ── the rest ────────────────────────────────────────────────────────────
    def test_no_start_prompt(self):
        self.assertFalse(self.resolve("--no-start-prompt")[1])
        self.assertFalse(self.resolve("-c", "lab", "--no-start-prompt")[1])

    def test_missing_configuration_file_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            self.resolve("-c", "does_not_exist")

    def test_shipped_configurations_load(self):
        # The real files in runConfigurations/ must stay loadable.
        shipped = os.path.join(os.getcwd(), "runConfigurations")
        for name in ("default", "robust"):
            with contextlib.redirect_stdout(io.StringIO()):
                config, _ = main.resolve_config(["-c", name, "--generations", "200"],
                                                config_dir=shipped)
            self.assertEqual(config["generations"], 200)
            self.assertEqual(config["max_depth"], 4)


class HopCountInput(unittest.TestCase):
    """job.numberOfHops is only known after a task has run, so formulas do not
    get it unless --hop-count-input is given."""

    HOPS = [t.name for t in main.buildTerminalRegistry()].index("job.numberOfHops")
    # Every other optional input on, so the lists below show the hop count only.
    OTHERS_ON = dict(transfer_time_input=True, estimated_transfer=True, profile_inputs=True)

    def test_left_out_by_default(self):
        self.assertFalse(main.default_config()["hop_count_input"])
        self.assertIn(self.HOPS, main.excluded_terminal_indices(False))

    def test_flag_brings_it_back(self):
        config, _ = main.resolve_config(["--hop-count-input"])
        self.assertTrue(config["hop_count_input"])
        self.assertEqual(main.excluded_terminal_indices(True, **self.OTHERS_ON), [])

    def test_combines_with_constant_terminals(self):
        other = self.HOPS + 1
        self.assertEqual(main.excluded_terminal_indices(False, [other], **self.OTHERS_ON),
                         [self.HOPS, other])
        self.assertEqual(main.excluded_terminal_indices(True, [other], **self.OTHERS_ON),
                         [other])


class TransferTimeInput(unittest.TestCase):
    """job.transferTime is logged for the satellite another scheduler chose and
    as 0 for the tasks it rejected, so formulas do not get it unless
    --transfer-time-input is given."""

    NAMES = [t.name for t in main.buildTerminalRegistry()]
    TRANSFER = NAMES.index("job.transferTime")
    HOPS = NAMES.index("job.numberOfHops")
    PAIR = NAMES.index("pair.transferEstimate")

    PROFILE = sorted(map([t.name for t in main.buildTerminalRegistry()].index, main.PROFILE_INPUTS))

    def test_left_out_by_default(self):
        self.assertFalse(main.default_config()["transfer_time_input"])
        self.assertEqual(main.excluded_terminal_indices(False),
                         sorted([self.TRANSFER, self.HOPS, self.PAIR] + self.PROFILE))

    def test_flag_brings_it_back(self):
        config, _ = main.resolve_config(["--transfer-time-input"])
        self.assertTrue(config["transfer_time_input"])
        self.assertFalse(config["hop_count_input"])
        self.assertEqual(main.excluded_terminal_indices(False, transfer_time_input=True,
                                                        estimated_transfer=True,
                                                        profile_inputs=True),
                         [self.HOPS])

    def test_independent_of_hop_count(self):
        self.assertEqual(main.excluded_terminal_indices(True, estimated_transfer=True,
                                                        profile_inputs=True),
                         [self.TRANSFER])

    def test_registry_indices_unchanged(self):
        # Every input stays in the registry and the new one is appended, so old
        # trees and results still map.
        self.assertEqual(len(self.NAMES), 19)
        self.assertEqual(self.TRANSFER, 5)
        self.assertEqual(self.HOPS, 6)
        self.assertEqual(self.PAIR, 18)


class ProfileInputs(unittest.TestCase):
    """The seven inputs the default loader builds from logged outcomes are left
    out unless --profile-inputs is given, and kept with --real-units, whose
    loader builds them from the simulator's parameters."""

    NAMES = [t.name for t in main.buildTerminalRegistry()]
    PROFILE = sorted(map([t.name for t in main.buildTerminalRegistry()].index, main.PROFILE_INPUTS))
    OTHERS_ON = dict(transfer_time_input=True, estimated_transfer=True)

    def test_seven_registry_inputs(self):
        self.assertEqual(len(self.PROFILE), 7)
        # None of them is the decoder's own: duration and energy constraint.
        for kept in ("job.executionTime", "job.transferTime", "sat.remainingEnergy"):
            self.assertNotIn(kept, main.PROFILE_INPUTS)

    def test_left_out_by_default(self):
        self.assertFalse(main.default_config()["profile_inputs"])
        self.assertEqual(main.excluded_terminal_indices(True, **self.OTHERS_ON), self.PROFILE)

    def test_flag_brings_them_back(self):
        config, _ = main.resolve_config(["--profile-inputs"])
        self.assertTrue(config["profile_inputs"])
        self.assertEqual(main.excluded_terminal_indices(True, profile_inputs=True,
                                                        **self.OTHERS_ON), [])

    def test_kept_with_real_units(self):
        self.assertEqual(main.excluded_terminal_indices(True, real_units=True,
                                                        **self.OTHERS_ON), [])

    def test_ablation_configuration_matches(self):
        # run_ablation's noprofile arm is main.py's default terminal set.
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "thesis", "experiments"))
        import run_ablation
        drop = set(run_ablation.CONFIGS["noprofile"]["dropTerminals"])
        self.assertEqual(drop, set(main.PROFILE_INPUTS)
                         | {"job.numberOfHops", "job.transferTime"})


class EstimatedTransfer(unittest.TestCase):
    """pair.transferEstimate is only given to formulas when the decoder uses
    the estimated transfer model (--estimated-transfer)."""

    PAIR = [t.name for t in main.buildTerminalRegistry()].index("pair.transferEstimate")

    def test_off_by_default(self):
        self.assertFalse(main.default_config()["estimated_transfer"])
        self.assertIn(self.PAIR, main.excluded_terminal_indices())

    def test_flag_turns_the_input_on(self):
        config, _ = main.resolve_config(["--estimated-transfer"])
        self.assertTrue(config["estimated_transfer"])
        self.assertNotIn(self.PAIR, main.excluded_terminal_indices(estimated_transfer=True))
        # The logged transfer time stays out unless asked for separately.
        names = [t.name for t in main.buildTerminalRegistry()]
        self.assertIn(names.index("job.transferTime"),
                      main.excluded_terminal_indices(estimated_transfer=True))


class RealUnitsAndOnlineDecoder(unittest.TestCase):
    """--real-units and --online-decoder are opt-in (literature_notes.md section 17)."""

    def test_off_by_default(self):
        config = main.default_config()
        self.assertFalse(config["real_units"])
        self.assertFalse(config["online_decoder"])

    def test_flags(self):
        config, _ = main.resolve_config(["--real-units", "--online-decoder"])
        self.assertTrue(config["real_units"] and config["online_decoder"])
        config, _ = main.resolve_config(["--no-online-decoder"])
        self.assertFalse(config["online_decoder"])

    def test_the_shipped_configuration_turns_all_three_on(self):
        config, _ = main.resolve_config(["-c", "realistic-online"])
        self.assertTrue(config["real_units"] and config["online_decoder"]
                        and config["estimated_transfer"])
        self.assertEqual(config["worlds_dir"], "data/realistic/worlds")

    def test_the_shipped_configuration_uses_the_chosen_fitness(self):
        # literature_notes.md section 19: fixed bounds, no energy term.
        config, _ = main.resolve_config(["-c", "realistic-online"])
        weights = (config["weight_jobs"], config["weight_time"], config["weight_energy"])
        self.assertEqual(weights, (0.60, 0.25, 0.0))
        self.assertTrue(main.online_fitness_is_the_chosen_one(config["fixed_bounds"], weights))


class FitnessWeights(unittest.TestCase):
    def test_defaults_are_the_evaluators(self):
        config, _ = main.resolve_config([])
        weights = (config["weight_jobs"], config["weight_time"], config["weight_energy"])
        self.assertEqual(weights, main.DEFAULT_FITNESS_WEIGHTS)
        evaluator = main.make_fitness_evaluator()
        self.assertEqual((evaluator.weightJobs, evaluator.weightTime, evaluator.weightEnergy),
                         main.DEFAULT_FITNESS_WEIGHTS)

    def test_flags_reach_the_evaluator(self):
        config, _ = main.resolve_config(["--weight-jobs", "1", "--weight-time", "0.5",
                                         "--weight-energy", "0"])
        weights = (config["weight_jobs"], config["weight_time"], config["weight_energy"])
        self.assertEqual(weights, (1.0, 0.5, 0.0))
        evaluator = main.make_fitness_evaluator(fixed_bounds=True, fitness_weights=weights)
        self.assertEqual((evaluator.weightJobs, evaluator.weightTime, evaluator.weightEnergy),
                         (1.0, 0.5, 0.0))
        self.assertTrue(evaluator.fixedBounds)

    def test_bad_weights_are_refused(self):
        for bad in ((-0.1, 0.25, 0.15), (0.0, 0.0, 0.0), (float("nan"), 0.25, 0.15),
                    (float("inf"), 0.25, 0.15)):
            with self.assertRaises(SystemExit):
                main.check_fitness_weights(bad)
        self.assertEqual(main.check_fitness_weights((1, 0, 0)), (1.0, 0.0, 0.0))

    def test_which_fitness_counts_as_the_chosen_one(self):
        chosen = main.online_fitness_is_the_chosen_one
        self.assertTrue(chosen(True, (0.60, 0.25, 0.0)))
        self.assertFalse(chosen(False, (0.60, 0.25, 0.0)))        # population-relative
        self.assertFalse(chosen(True, (0.60, 0.25, 0.15)))        # energy term kept
        self.assertFalse(chosen(True, (1.0, 0.0, 0.0)))           # C alone: the comparison arm

    def test_a_weight_that_is_not_a_number_is_refused(self):
        with self.assertRaises(SystemExit):
            main.check_fitness_weights((0.6, None, 0.0))


if __name__ == "__main__":
    unittest.main()
