# Written by Pablo Fernández Ríos and Yare Brea Espinosa
import struct
import argparse

# Keeps only the low 3 bytes of a cell (indexing weights, or destination cells)
LOW_BYTES_MASK = 0x00FFFFFF


def read_bin(filepath: str) -> list[int]:
    """Read a compiled automaton, whose cells are 4-byte little-endian words,
    checking the file is well formed and returning every cell as an integer in a list.
    """
    if not filepath.endswith(".bin"):
        raise ValueError("Error: the chosen file must have the '.bin' extension")

    try:
        with open(filepath, 'rb') as f:
            data = f.read()

        # The first cell holds the number of useful cells (itself excluded)
        cell_count = int.from_bytes(data[:4], "little", signed=False)

        if cell_count != (len(data) // 4) - 1:
            raise ValueError("Error: the compiled file does not hold the number of cells its first cell claims")
        # '<' = little endian, 'I' = unsigned int (4 bytes)
        return list(struct.unpack(f'<{cell_count}I', data[4:]))  # Start at byte 4 to skip the count cell

    except FileNotFoundError:
        raise FileNotFoundError(f"Error: could not find the file {filepath}. Check the full name and that it is in this directory.")

    except Exception as e:
        raise Exception(f"Error: {e}")


def index_automaton(cells: list[int]) -> list[int]:
    """Recursively assign the indexing weights to the states of the automaton"""
    # The first cell (state 0, the final state) gets weight 1
    cells[0] |= 1  # or-ing a 1 into the low 3 bytes writes the weight
    # Start reading at the second cell (state 1), which we know is the initial state
    start_index = 1

    visited: set[int] = set()  # Set used to avoid recomputing shared states
    _assign_weights(start_index, cells, visited)  # This walks and indexes everything
    return cells


def _assign_weights(index: int, cells: list[int], visited: set[int]) -> int:
    if index == 0:  # Final state, return 1 (base case of the recursion)
        return 1

    if index in visited:  # Already computed, so read the weight straight off the cell
        return cells[index] & LOW_BYTES_MASK

    visited.add(index)

    # The state's first cell holds the number of transitions in its high byte
    num_transitions = cells[index] >> 24  # Shifting keeps only the high byte

    weight = 0
    for transition in range(index + 1, index + 1 + num_transitions):  # Inspect the state's transition cells
        dest_cell = cells[transition] & LOW_BYTES_MASK  # The low 3 bytes hold the destination index
        weight += _assign_weights(dest_cell, cells, visited)

    cells[index] |= (weight & LOW_BYTES_MASK)  # Write the weight into the low 3 bytes of the state's info cell
    return weight


def write_bin(filepath: str, cells: list[int]):
    if not filepath.endswith(".bin"):
        raise ValueError("Error: the file to write the compiled automaton to must have the '.bin' extension")
    try:
        cell_count = len(cells)
        with open(filepath, "wb") as f:
            f.write(struct.pack('<I', cell_count))  # Count cell (first cell of the file, not part of cells)
            f.write(struct.pack(f'<{cell_count}I', *cells))  # The * unpacks the list
    except Exception as e:
        raise Exception(f"Error: {e}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(description="Assign the indexing weights to a compiled acyclic finite automaton.")
    parser.add_argument("input_file", help=".bin file holding the unindexed automaton")
    parser.add_argument("output_file", help="output .bin file with the indexing weights assigned")
    args = parser.parse_args()  # Maps console arguments onto the parser's and handles errors automatically

    try:
        cells = read_bin(args.input_file)
        index_automaton(cells)
        write_bin(args.output_file, cells)
    except Exception as e:
        print(e)
