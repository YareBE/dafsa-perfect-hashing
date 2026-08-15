# dafsa-perfect-hashing

A numbered minimal acyclic deterministic finite automaton that maps each word of a
dictionary to its position in lexicographic order, and back, in time proportional to the
length of the word and without storing the words anywhere.

## The problem

A dictionary of several hundred thousand words can be stored as a minimal acyclic
automaton: common prefixes share a path from the start, and common suffixes share a path
into the end, so `discounting` and `dismounting` occupy far less space than the two
strings would. The catch is that once the words are merged into a graph, they are no
longer *there* — you can test membership, but you cannot ask "which word is this?" or
"where does this word rank?" without walking the whole structure.

Adding a *numbering* fixes that. If every state records how many words are accepted from
it, then ranking a word becomes a walk down its own path, adding up the words you step
over on the way; and recovering a word from its rank becomes the same walk driven by
subtraction. Both directions cost O(length of the word), independent of dictionary size,
and the dictionary itself is never stored as text. This gives a **minimal perfect hash**
between words and `1..N` that, unlike a normal perfect hash, is also order preserving and
invertible.

![The tiny.txt automaton, with each state's weight in red](images/tiny-automaton.png)

Above is the whole of `tiny.txt` as an automaton, with each state's weight in red. Both
`dis-` and `re-` lead into state 5, and `-c-` and `-m-` both leave it for state 6, so
`discount…` and `dismount…` share every state from `-ount` onwards; the four endings then
reconverge before the final state. The weights are just sums over the outgoing branches:
4 + 4 = 8 at state 5, 8 + 8 = 16 at the start. *(States are numbered sequentially here; the
cell table further down uses byte offsets into the file, so the numbers differ.)*

It is worth being precise about what this buys, because the usual comparison flatters it.
A hash table answers in O(1) *table operations*, but computing the hash of a *k*-character
word already costs O(*k*), so a walk of length *k* is not really losing time complexity —
it is trading a stored copy of every string for a walk over a graph in which the common
prefixes and suffixes exist only once. The space is the win. What comes free on top is that
the hash is order preserving and invertible, which an ordinary perfect hash gives you
neither of.

There is also something worth noticing about *where* this sits. Hashing sounds like a
problem for a data structure, yet the device doing the work here is a deterministic finite
automaton — the weakest machine in the Chomsky hierarchy. No pushdown automaton, no stack,
no Turing machine.

## Design notes

**Weights on states, not on transitions.** Each state's info cell carries the number of
distinct words accepted from that state. Ranking then never needs to look inside a
subtree: at each state you walk the transitions whose symbol sorts before your character,
add the destination's weight, and descend on the match. Every word you skipped is
accounted for by a single integer read. `siw.py` computes these weights bottom-up with
memoisation over a `visited` set — necessary rather than merely faster, because the whole
point of minimisation is that states are shared, so a naive recursion would revisit the
same suffix state once per path reaching it.

**Everything packed into 32-bit cells, with no pointers.** A state is not an object but a
contiguous run of cells: an info cell followed by its transition cells. The high byte of
an info cell is the number of transitions, and its low 3 bytes are the weight; the high
byte of a transition cell is the symbol, and its low 3 bytes are the index of the
destination's info cell. Because a state's transitions are physically adjacent to its
header, iterating them is a range over an integer list, and the file loads with a single
`struct.unpack`. The cost of this is spelled out under limitations: 24-bit fields.

**End of word is a real transition, not a flag.** Acceptance is encoded as a transition on
`'\0'` leading to state 0, the unique final state, whose weight is 1. This is what makes
the counting uniform — a state that both ends a word and continues (`discount`, which is a
prefix of `discounted`) needs no special case, because its `'\0'` transition contributes
exactly 1 to its weight like any other branch. It also means "is this a word?" and "how
many words are below here?" are answered by the same mechanism.

**Not building objects in the hot loop.** `State` exists and is used for readability, but
both `word_to_index` and `index_to_word` read a destination's weight straight out of the
integer list rather than constructing a `State` for a node they may be about to skip. A
`State` is only materialised once the walk actually commits to moving into it.

## Layout of a compiled automaton

The file is a sequence of 4-byte little-endian cells. The very first cell is a count of
the cells that follow; after that, `cells[0]` is the final state and `cells[1]` is the
initial state.

```
info cell        [ 8 bits: number of transitions ][ 24 bits: weight  ]
transition cell  [ 8 bits: symbol                ][ 24 bits: dest    ]
```

Here is the real head of `tiny.bin` once indexed, as printed by walking the cells:

```
cell   raw          kind    meaning
0      0x00000001   INFO    0 transitions, weight 1     <- the final state
1      0x02000010   INFO    2 transitions, weight 16    <- initial state: 16 words
2      0x64000004   TRANS   'd' -> cell 4  (weight 8)
3      0x72000020   TRANS   'r' -> cell 32 (weight 8)
...
8      0x02000008   INFO    2 transitions, weight 8
9      0x6300000B   TRANS   'c' -> cell 11 (weight 4)
10     0x6D00000B   TRANS   'm' -> cell 11 (weight 4)   <- 'disc-' and 'dism-' share a state
...
19     0x04000004   INFO    4 transitions, weight 4
20     0x00000000   TRANS   '\0' -> cell 0              <- 'discount' ends here
21     0x65000018   TRANS   'e'  -> cell 24 (weight 1)  <- 'discounted'
22     0x6900001C   TRANS   'i'  -> cell 28 (weight 1)  <- 'discounting'
23     0x7300001A   TRANS   's'  -> cell 26 (weight 1)  <- 'discounts'
```

Cells 9 and 10 are the minimisation doing its job: `discount…` and `dismount…` differ only
in one letter, so both transitions point at the *same* `-ount…` state, and that state's
weight of 4 is counted once but reached twice.

## Running it

`siw.py` takes a compiled automaton and writes the same automaton with weights assigned;
`nadfa.py` then answers queries against the indexed file.

```
$ python siw.py tiny.bin tiny_indexed.bin

$ echo discounts | python nadfa.py -i tiny_indexed.bin
4

$ echo 4 | python nadfa.py -w tiny_indexed.bin
discounts

$ python nadfa.py -d tiny_indexed.bin
discount
discounted
discounting
discounts
dismount
...
```

`-d` lists every accepted word, `-i` maps words on stdin to indices (`unknown` if the word
is not in the dictionary), and `-w` maps indices back to words (`index out of bounds`
outside `1..N`).

### Worked example

Take `discounts` against the cells above. Start at cell 1 with `index = 1`, and append
`'\0'` to the word so the walk always ends at the final state.

| step | state | symbol | transitions skipped | index |
|------|-------|--------|---------------------|-------|
| `d`  | 1     | `'d'`  | none (`'d'` is first) | 1 |
| `i`  | 4     | `'i'`  | none                  | 1 |
| `s`  | 6     | `'s'`  | none                  | 1 |
| `c`  | 8     | `'c'`  | none (`'c'` before `'m'`) | 1 |
| `ount` | 11 → 19 |      | single transitions each | 1 |
| `s`  | 19    | `'s'`  | `'\0'`, `'e'`, `'i'` — weights 1 + 1 + 1 | 4 |

The walk lands on the final state, so `discounts` has index 4 — it is the fourth word in
lexicographic order, and we never compared it against another string. Going the other way,
`index_to_word(4)` repeats the walk subtracting instead of adding.

### Tests

```
$ python -m pytest test_nadfa.py -q
34 passed
```

The tests check the property that matters rather than individual lookups: across all
16,005 words of `small.txt`, `word_to_index` is a bijection onto `1..16005`, it agrees
with lexicographic order, and `index_to_word` inverts it.

## Known limitations

- **The compiler is not included.** `tiny.bin` and `small.bin` are compiled automata
  produced by a tool provided with the course; building a minimal automaton from a plain
  word list is not part of this work. Both files are committed so the code can be run, but
  a new dictionary cannot be compiled with what is here.
- **24-bit fields.** Destination indices and weights share 3 bytes, capping the automaton
  at 2^24 cells and the dictionary at 2^24 words. The larger dictionaries this was tested
  against fit comfortably, but the format does not extend.
- **Transitions must be sorted.** `word_to_index` stops scanning at the first symbol
  greater than the one it wants, which is only correct because the compiler emits each
  state's transitions in lexicographic order. It is an assumption about the input format,
  not something the code checks.
- **One byte per symbol.** The alphabet is `chr(0)`–`chr(255)`. Input is decoded as UTF-8
  with a latin-1 fallback, so non-ASCII words work only if the automaton was compiled with
  the same byte-level convention.
- **Recursion.** Listing words and assigning weights both recurse to a depth equal to the
  longest word, which is fine for natural-language dictionaries but is not guarded.

## Attribution

Coursework for Automata and Formal Languages, second year of the AI degree at the
Universidade da Coruña, written in a pair by **Yare Brea Espinosa** and **Pablo Fernández
Ríos**. Comments and identifiers have been translated from Spanish to English; the
algorithms are unchanged.

Licensed under the MIT License — see [LICENSE](LICENSE).
