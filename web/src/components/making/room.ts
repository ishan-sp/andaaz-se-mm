import { useEffect } from "react";
import type { Making } from "../../lib/making";
import { nearest } from "../../lib/making";
import type { Story } from "../../lib/story";
import type { Place, Scene } from "../Reel";

export interface Act { scene: Scene; onFrame?: (frame: number) => void; onTurn?: (dx: number, dy: number) => void }

/** What every chapter gets: the data, the size of the stage, and ways to act on it. */
export interface Room {
  made: Making; story: Story; w: number; h: number;
  /** Arranges the pictures. */
  act: (act: Act) => void;
  /** Plays this moment of the real video in the corner. */
  play: (start: number, end: number, label?: string) => void;
}

export const INK = "#1d1613";
export const HALDI = "#f8bf29";
export const CARROT = "#bf2a1a";
export const LINE = "#d9d3cd";
export const GONE: Place = { x: 0, y: 0, w: 4, a: 0 };

export function useAct(room: Room, scene: Scene, onFrame?: Act["onFrame"], onTurn?: Act["onTurn"]) {
  const { act } = room;
  useEffect(() => act({ scene, onFrame, onTurn }), [act, scene]); // eslint-disable-line -- the scene changes with them
}

/** The whole film as a thin line along an edge, so what was lifted out of it stays in its context. */
export const strip = (made: Making, n: number, w: number, y: number, a = 0.5): Place => {
  const size = Math.max(w / made.frames.times.length, 22);
  return { x: size / 2 + (made.frames.times[n] / Math.max(made.duration, 1)) * (w - size), y, w: size, a };
};

export interface Slot { group: number; tile: number; of: number }

/** Gives each wanted frame its own picture. A frame wanted twice gets a copy. */
export function cast(made: Making, groups: number[][]): { extra: number[]; slots: Map<number, Slot> } {
  const extra: number[] = [];
  const slots = new Map<number, Slot>();
  const base = made.frames.times.length;
  groups.forEach((times, group) => times.forEach((t, tile) => {
    const frame = nearest(made.frames.times, t);
    const n = slots.has(frame) ? base + extra.push(frame) - 1 : frame;
    slots.set(n, { group, tile, of: times.length });
  }));
  return { extra, slots };
}

export const percent = (x: number | null | undefined) => `${Math.round((x ?? 0) * 100)}%`;
export const spell = (t: number) => `${Math.floor(t / 60)}:${(t % 60).toFixed(t % 1 ? 1 : 0).padStart(t % 1 ? 4 : 2, "0")}`;
