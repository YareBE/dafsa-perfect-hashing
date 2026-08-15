# Written by Pablo Fernández Ríos and Yare Brea Espinosa
import argparse
import sys  # Needed to report errors on stderr
from siw import read_bin

LOW_BYTES_MASK = 0x00FFFFFF
EMPTY_WORD = ""


class UnknownWord(Exception):
    pass


class IndexOutOfRange(Exception):
    pass


class UnindexedAutomaton(Exception):
    pass


class State:
    def __init__(self, cells: list[int], index: int):
        self.cells = cells  # Keep a reference to the cells (cheaper than copying them all)
        self.info_index = index  # Index of the state's first cell
        # Number of cells in the state, read from the info cell (+ 1 to count the info cell itself)
        self.num_cells = (cells[index] >> 24) + 1

    @property  # A getter keeps access to the weight clean and matches the name used in the pseudocode
    def weight(self) -> int:
        weight = self.cells[self.info_index] & LOW_BYTES_MASK  # The weight lives in the info cell
        if weight > 0:
            return weight
        else:
            raise UnindexedAutomaton("Error: the automaton is not indexed. You can index it with siw.py")

    def is_final(self) -> bool:
        return self.num_cells <= 1  # With no transition cells at all, this is the final state


class Nadfa:
    def __init__(self, cells: list[int]):
        self.cells = cells
        self.initial_state = State(cells, 1)  # Start at state 1 (cell 1)

    def list_words(self):
        """Start the recursive walk that lists every accepted word."""
        self._walk(self.initial_state, EMPTY_WORD)

    def _walk(self, state: State, prefix: str):
        """Explore the automaton depth first, accumulating characters in prefix"""
        # Iterate over the current state's transition cells
        for transition in range(state.info_index + 1, state.info_index + state.num_cells):

            # Pull out the symbol
            symbol = chr(state.cells[transition] >> 24)
            dest = state.cells[transition] & LOW_BYTES_MASK

            if symbol == chr(0):  # The end-of-word character ('\0')
                print(prefix)
            else:
                # An ordinary letter, so build the next state and recurse,
                # adding the character to the prefix built so far
                dest_state = State(state.cells, dest)
                self._walk(dest_state, prefix + symbol)

    def word_to_index(self, word: str) -> int:
        # NOTE: this implementation assumes the transition cells are sorted
        # lexicographically, as the assignment specifies
        word = word + chr(0)  # Append the end-of-word marker so we always land on the final state
        index = 1
        state = self.initial_state

        for i in range(len(word)):
            found = False  # Tells us when we have reached a dead end
            # Iterate only over the state's real transitions, not over all 256 symbols

            for transition in range(state.info_index + 1, state.info_index + state.num_cells):
                symbol = chr(state.cells[transition] >> 24)  # Shift off the low 3 bytes to keep the symbol

                if symbol < word[i]:
                    dest = state.cells[transition] & LOW_BYTES_MASK
                    # Add every word skipped by this transition, without building a State for it
                    index += state.cells[dest] & LOW_BYTES_MASK
                elif symbol == word[i]:  # Reached the current character, so stop accumulating and descend
                    dest = state.cells[transition] & LOW_BYTES_MASK
                    state = State(state.cells, dest)
                    found = True  # So far the word does exist in the automaton
                    break  # Transitions are sorted, so there is nothing left to add
                else:
                    break  # A larger character: since they are sorted, there will be no match

            if not found:
                raise UnknownWord()

        if state.is_final():
            return index
        else:
            raise UnknownWord()

    def index_to_word(self, index: int) -> str:
        if index < 1 or index > self.initial_state.weight:
            raise IndexOutOfRange()

        state = self.initial_state
        remaining = index
        word = EMPTY_WORD

        while remaining != 0:
            # Iterate only over the state's real transitions
            for transition in range(state.info_index + 1, state.info_index + state.num_cells):
                dest = state.cells[transition] & LOW_BYTES_MASK

                # Read the weight straight off the list to decide
                dest_weight = state.cells[dest] & LOW_BYTES_MASK

                if remaining > dest_weight:
                    remaining -= dest_weight
                else:
                    # Only build the new State once we are actually going to move into it,
                    # which keeps the class useful without paying for it on every step
                    next_state = State(state.cells, dest)

                    # We drop the index i used in the pseudocode and just append c to the word
                    word += chr(state.cells[transition] >> 24)

                    state = next_state

                    if state.is_final():
                        remaining -= 1
                    break  # Equivalent to the pseudocode's exit forloop

        return word[:-1]  # Drop the end-of-word marker ('\0')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Dictionary and indexing over a numbered minimal acyclic deterministic finite automaton.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("-d", action="store_true", help="List every word the automaton accepts")
    group.add_argument("-i", action="store_true", help="Read words from stdin and write their index (or 'unknown')")
    group.add_argument("-w", action="store_true", help="Read indices from stdin and write the matching word (or 'index out of bounds')")
    parser.add_argument("automaton", help=".bin file holding the indexed automaton")
    args = parser.parse_args()

    stdin = sys.stdin.buffer  # Read raw bytes so we control the decoding ourselves

    try:
        automaton = Nadfa(read_bin(args.automaton))

        if args.d:
            automaton.list_words()

        elif args.i:
            for raw_line in stdin:
                try:
                    line = raw_line.decode('utf-8')  # Try UTF-8 first (ñ and some accents were a problem)
                except UnicodeDecodeError:
                    line = raw_line.decode('latin-1')  # Fall back to latin-1

                word = line.rstrip('\r\n')  # Strip stray characters that would break the lookup
                try:
                    print(automaton.word_to_index(word))
                except UnknownWord:
                    print("unknown")

        elif args.w:
            for raw_line in stdin:
                try:
                    line = raw_line.decode('utf-8')  # Try UTF-8 first (ñ and some accents were a problem)
                except UnicodeDecodeError:
                    line = raw_line.decode('latin-1')  # Fall back to latin-1
                clean_line = line.rstrip('\r\n')

                if not clean_line:
                    continue  # Skip blank lines if there are any
                try:
                    index = int(clean_line)
                    print(automaton.index_to_word(index))
                except (IndexOutOfRange, ValueError):
                    print("index out of bounds")

    except Exception as e:
        # File and binary-format errors go to stderr
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
