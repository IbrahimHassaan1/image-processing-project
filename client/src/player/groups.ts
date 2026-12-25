/**
 * Union-find joined groups (T046, US4) — FR-017: joined pieces move as ONE object.
 *
 * When a piece snaps to a locked neighbour the two groups merge; dragging any member
 * drags the whole group. This is the classic union-find with path compression and
 * union by size, so `find` is effectively O(1) amortised — at 10,000 pieces a drag
 * frame does `1 find + groupSize` position updates and nothing else (R7).
 *
 * Pure data structure; the renderer owns sprite transforms, `snap.ts` owns when a
 * union happens. Deterministic root choice (larger root wins) keeps saves reproducible.
 */

export class GroupFinder {
  /** piece index -> parent index (self-root when `parent[i] === i`). */
  private parent: number[];
  /** root index -> group size (valid at roots only). */
  private size: number[];
  private groups: number;

  constructor(readonly count: number) {
    this.parent = Array.from({ length: count }, (_, i) => i);
    this.size = new Array<number>(count).fill(1);
    this.groups = count;
  }

  /** Compressed find — also the group id used by saves (`find(i)`). */
  find(i: number): number {
    if (i < 0 || i >= this.count) throw new RangeError(`piece index out of range: ${i}`);
    let root = i;
    while (this.parent[root] !== root) root = this.parent[root];
    while (this.parent[i] !== root) {
      const next = this.parent[i];
      this.parent[i] = root;
      i = next;
    }
    return root;
  }

  /** Merge the groups of two pieces; true when a merge actually happened. */
  union(a: number, b: number): boolean {
    let ra = this.find(a);
    let rb = this.find(b);
    if (ra === rb) return false;
    // Union by size; deterministic root (larger group wins, ties -> smaller index).
    if (this.size[ra] < this.size[rb] || (this.size[ra] === this.size[rb] && rb < ra)) {
      [ra, rb] = [rb, ra];
    }
    this.parent[rb] = ra;
    this.size[ra] += this.size[rb];
    this.groups--;
    return true;
  }

  connected(a: number, b: number): boolean {
    return this.find(a) === this.find(b);
  }

  groupSize(i: number): number {
    return this.size[this.find(i)];
  }

  groupCount(): number {
    return this.groups;
  }

  /** All member indices of `i`'s group, ascending — used to move a group as one. */
  members(i: number): number[] {
    const root = this.find(i);
    const out: number[] = [];
    for (let j = 0; j < this.count; j++) {
      if (this.find(j) === root) out.push(j);
    }
    return out;
  }

  /**
   * Group ids keyed by piece index — the `group_id` a save records (root index
   * stringified; any stable label works, roots are stable between unions).
   */
  groupIds(): string[] {
    return Array.from({ length: this.count }, (_, i) => String(this.find(i)));
  }
}

/**
 * High-level join/move helper over a positional store: what the player calls after a
 * successful snap, and during a drag of ANY group member.
 */
export interface Positionable {
  x: number;
  y: number;
}

export class GroupManager<T extends Positionable> {
  readonly finder: GroupFinder;

  constructor(readonly items: T[]) {
    this.finder = new GroupFinder(items.length);
  }

  indexOf(item: T): number {
    const i = this.items.indexOf(item);
    if (i < 0) throw new RangeError("unknown piece in group manager");
    return i;
  }

  /** Join two pieces' groups after a successful snap (FR-017). */
  join(a: T, b: T): boolean {
    return this.finder.union(this.indexOf(a), this.indexOf(b));
  }

  /** Move a piece — and its whole group — by a delta (drag semantics). */
  moveBy(item: T, dx: number, dy: number): void {
    const root = this.finder.find(this.indexOf(item));
    for (let i = 0; i < this.items.length; i++) {
      if (this.finder.find(i) === root) {
        this.items[i].x += dx;
        this.items[i].y += dy;
      }
    }
  }

  groupOf(item: T): T[] {
    return this.finder.members(this.indexOf(item)).map((i) => this.items[i]);
  }
}
