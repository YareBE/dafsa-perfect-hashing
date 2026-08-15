"""Tests for the numbered MADFA.

They cover the property that matters: over the whole dictionary, word -> index is a
bijection onto 1..N that preserves lexicographic order, and index -> word inverts it.
"""

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).parent
PYTHON = sys.executable
sys.path.insert(0, str(REPO))

import siw    # noqa: E402
import nadfa  # noqa: E402

LOW_BYTES_MASK = 0x00FFFFFF


def load_words(name: str) -> list[str]:
    with open(REPO / name, "r", encoding="latin-1") as f:
        return [line.rstrip("\r\n") for line in f if line.rstrip("\r\n")]


@pytest.fixture(scope="module")
def tiny() -> nadfa.Nadfa:
    """tiny.bin, indexed in memory."""
    cells = siw.index_automaton(siw.read_bin(str(REPO / "tiny.bin")))
    return nadfa.Nadfa(cells)


@pytest.fixture(scope="module")
def small() -> nadfa.Nadfa:
    cells = siw.index_automaton(siw.read_bin(str(REPO / "small.bin")))
    return nadfa.Nadfa(cells)


# --- the binary format ------------------------------------------------------

class TestFormat:
    def test_read_bin_rejects_wrong_extension(self):
        with pytest.raises(ValueError, match=r"\.bin"):
            siw.read_bin("dictionary.txt")

    def test_read_bin_missing_file(self):
        with pytest.raises(FileNotFoundError):
            siw.read_bin("nosuchfile.bin")

    def test_final_state_has_weight_one(self, tiny):
        # Cell 0 is the final state; indexing gives it weight 1
        assert tiny.cells[0] & LOW_BYTES_MASK == 1

    def test_initial_state_weight_is_dictionary_size(self, tiny):
        # The initial state's weight is the number of words the automaton accepts
        assert tiny.initial_state.weight == len(load_words("tiny.txt"))

    def test_suffix_sharing(self, tiny):
        """The 'disc-' and 'dism-' branches must land on the same state: that
        shared '-ount' suffix is what makes the automaton minimal."""
        state = tiny.initial_state
        for ch in "dis":
            state = self._step(state, ch)
        dests = {}
        for t in range(state.info_index + 1, state.info_index + state.num_cells):
            symbol = chr(state.cells[t] >> 24)
            dests[symbol] = state.cells[t] & LOW_BYTES_MASK
        assert dests["c"] == dests["m"]

    @staticmethod
    def _step(state: nadfa.State, ch: str) -> nadfa.State:
        for t in range(state.info_index + 1, state.info_index + state.num_cells):
            if chr(state.cells[t] >> 24) == ch:
                return nadfa.State(state.cells, state.cells[t] & LOW_BYTES_MASK)
        raise AssertionError(f"no transition on {ch!r}")


# --- the worked example in the README ---------------------------------------

class TestWorkedExample:
    @pytest.mark.parametrize("word,index", [
        ("discount", 1),
        ("discounted", 2),
        ("discounting", 3),
        ("discounts", 4),
        ("dismount", 5),
        ("recount", 9),
        ("remounts", 16),
    ])
    def test_word_to_index(self, tiny, word, index):
        assert tiny.word_to_index(word) == index

    @pytest.mark.parametrize("index,word", [
        (1, "discount"),
        (4, "discounts"),
        (16, "remounts"),
    ])
    def test_index_to_word(self, tiny, index, word):
        assert tiny.index_to_word(index) == word


# --- the properties that actually matter ------------------------------------

class TestBijection:
    def test_tiny_is_a_bijection_onto_1_n(self, tiny):
        words = load_words("tiny.txt")
        indices = sorted(tiny.word_to_index(w) for w in words)
        assert indices == list(range(1, len(words) + 1))

    def test_tiny_round_trip(self, tiny):
        for word in load_words("tiny.txt"):
            assert tiny.index_to_word(tiny.word_to_index(word)) == word

    def test_index_order_is_lexicographic(self, tiny):
        words = load_words("tiny.txt")
        by_index = sorted(words, key=tiny.word_to_index)
        assert by_index == sorted(words)

    def test_small_is_a_bijection_onto_1_n(self, small):
        """16005 words: the interesting case, since states are heavily shared."""
        words = load_words("small.txt")
        indices = sorted(small.word_to_index(w) for w in words)
        assert indices == list(range(1, len(words) + 1))

    def test_small_round_trip(self, small):
        for word in load_words("small.txt"):
            assert small.index_to_word(small.word_to_index(word)) == word


# --- error paths ------------------------------------------------------------

class TestErrors:
    @pytest.mark.parametrize("word", ["notaword", "discoun", "", "discounts!"])
    def test_unknown_words_raise(self, tiny, word):
        with pytest.raises(nadfa.UnknownWord):
            tiny.word_to_index(word)

    def test_prefix_of_a_word_is_not_a_word(self, tiny):
        """'discoun' is a path in the automaton but not an accepted word."""
        with pytest.raises(nadfa.UnknownWord):
            tiny.word_to_index("discoun")

    @pytest.mark.parametrize("index", [0, -1, 17, 9999])
    def test_out_of_range_indices_raise(self, tiny, index):
        with pytest.raises(nadfa.IndexOutOfRange):
            tiny.index_to_word(index)

    def test_unindexed_automaton_is_reported(self):
        """Reading the weight of an automaton siw.py has not indexed must not
        silently return 0."""
        cells = siw.read_bin(str(REPO / "tiny.bin"))  # deliberately not indexed
        automaton = nadfa.Nadfa(cells)
        with pytest.raises(nadfa.UnindexedAutomaton):
            _ = automaton.initial_state.weight


# --- the command line -------------------------------------------------------

class TestCLI:
    @staticmethod
    def run(args: list[str], stdin_text: str = "") -> str:
        result = subprocess.run(
            [PYTHON, str(REPO / "nadfa.py")] + args,
            input=stdin_text.encode("utf-8"),
            capture_output=True, cwd=REPO,
        )
        return result.stdout.decode("utf-8").replace("\r\n", "\n")

    @pytest.fixture(scope="class")
    def indexed(self, tmp_path_factory):
        out = tmp_path_factory.mktemp("bin") / "tiny_indexed.bin"
        cells = siw.index_automaton(siw.read_bin(str(REPO / "tiny.bin")))
        siw.write_bin(str(out), cells)
        return str(out)

    def test_d_lists_every_word_in_order(self, indexed):
        out = self.run(["-d", indexed]).split("\n")
        assert [w for w in out if w] == load_words("tiny.txt")

    def test_i_reports_unknown_words(self, indexed):
        out = self.run(["-i", indexed], "discount\nnotaword\n")
        assert out.split("\n")[:2] == ["1", "unknown"]

    def test_w_reports_out_of_bounds(self, indexed):
        out = self.run(["-w", indexed], "1\n17\n")
        assert out.split("\n")[:2] == ["discount", "index out of bounds"]

    def test_w_rejects_non_numeric_input(self, indexed):
        out = self.run(["-w", indexed], "banana\n")
        assert out.split("\n")[0] == "index out of bounds"
