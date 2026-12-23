// Run by test_blocks.py: the changes of the blocks, only on the text.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [, , module, program] = process.argv;
const { add, always, denied, literal, move, parse, plan, remove, replace, write } = await import(pathToFileURL(module));
const text = readFileSync(program, "utf8").replaceAll("\r\n", "\n"), all = parse(text), of = (name, now = text) => parse(now).filter(x => x.group === name);

// everything is found, in its place
assert.deepEqual([...new Set(all.map(x => x.kind))], ["fact", "rule", "plan"]);
for (const x of all) assert.equal(text.slice(x.start, x.end), x.core);
assert.equal(of("+!pursue/0").length, 9);
assert.equal(of("+!answer/1").length, 2);
const first = of("+!pursue/0")[0];
assert.deepEqual(first.when, ["committed(G)", "missing(G, 0)", "builds(G, A)", "can(A)"]);
assert.deepEqual(first.body, ["-committed(G)", ".play(A)"]);
assert.equal(first.last, first.line + 1);
assert.deepEqual(of("+!deliberate/0")[0].when.at(-1), "not (missing(H, 0) & H \\== G)");
assert.deepEqual(of("+!deliberate/0")[0].body, []);

// what is written says the same
for (const x of all.filter(x => x.kind === "plan")) {
  const [again] = parse(plan(x));
  assert.deepEqual([again.head, again.when, again.body], [x.head, x.when, x.body]);
}
for (const x of ["can(A)", "not rich", ".play(roll)", "-+committed(G)", "!go", "f(g(1, 2), \"a,b)\")"]) assert.equal(write(literal(x)), x);
assert.deepEqual(["not rich", "not (a & b)", "nothing", "rich"].map(denied), ["rich", "(a & b)", null, null]);
for (const x of ["R = 2 * N", "not (a & b)", "a(1) & b(2)", "(a)", "X > 1"]) assert.equal(literal(x), null);

// a change touches only its rule
const items = of("+!decide/0"), changed = replace(text, items[1], plan({ ...items[1], when: ["can(roll)"] }));
assert.equal(changed.split("\n").filter((line, i) => line !== text.split("\n")[i]).length, 1);
assert.equal(replace(text, items[1], "+!decide : can(roll <- .play(roll)."), null);
assert.equal(replace(text, items[1], "+!decide. +!other."), null);
assert.equal(replace(text, items[1], "+!other."), null);

const moved = move(text, items, 3, 0);
assert.deepEqual(of("+!decide/0", moved).map(x => x.core), [3, 0, 1, 2].map(i => items[i].core));
assert.equal(move(moved, of("+!decide/0", moved), 0, 3), text);
assert.equal(remove(text, items[0]).length, text.length - items[0].core.length - 1);

// also with the ends of line of Windows
const crlf = text.replaceAll("\n", "\r\n"), there = of("+!decide/0", crlf);
assert.deepEqual(parse(crlf).map(x => [x.kind, x.line, x.note]), all.map(x => [x.kind, x.line, x.note]));
assert.equal(remove(crlf, there[0]), remove(text, items[0]).replaceAll("\n", "\r\n"));
assert.equal(move(crlf, there, 3, 0), moved.replaceAll("\n", "\r\n"));

// a new one goes before that which always applies
const added = of("+!decide/0", add(text, items, "+!decide : rich <- .play(end_turn)."));
assert.deepEqual([added.length, always(added[3]), always(added[4])], [5, false, true]);
assert.equal(add("", [], "a."), "a.\n");
assert.equal(add("a(1). // one\nb.", parse("a(1). // one\nb.").slice(0, 1), "a(2)."), "a(1). // one\na(2).\nb.");

// what is not understood is let alone
const odd = '+!a <- .print("no. <- end"). // x. y\n+!b : c /* d. */ <- e.\n{ include("x") }.\n+!c : a | b <- d(1.5).\n+!d : z';
assert.deepEqual(parse(odd).map(x => x.kind), ["plan", "other", "other", "plan", "broken"]);
assert.deepEqual(parse(odd)[3].when, ["(a | b)"]);
console.log(JSON.stringify([changed, moved, add(text, items, "+!decide : rich <- .play(end_turn).")]));
