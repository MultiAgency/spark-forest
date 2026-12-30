// One share of a list, so several machines can divide a run between them.
// Every item falls in exactly one share. "2/4" is the second of four.
export function part<T>(all: readonly T[], share: string): T[] {
  const found = /^([1-9]\d?)\/([1-9]\d?)$/.exec(share), [at, of] = [Number(found?.[1]), Number(found?.[2])];
  if (!found || at > of || of > all.length) throw new RangeError(`--part needs a share of the ${all.length} there are, as in --part=2/4. Got “${share}”.`);
  return all.filter((_, index) => index % of === at - 1);
}
