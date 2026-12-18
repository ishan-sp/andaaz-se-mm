import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import { changeStory, getStory, RecipeApiError } from "./api";
import { preview } from "./story";
import type { Change, Story } from "./story";

export interface Notice { text: string; undo?: boolean; retry?: Change }

/** The recipe on screen, and the only way to change it. */
export function useStory(id: string, enabled: boolean) {
  const cache = useQueryClient();
  const key = ["story", id];
  const links = useRef({ at: 0, media: undefined as Story["media"] | undefined });
  const [notice, setNotice] = useState<Notice>();
  const [changed, setChanged] = useState<ReadonlySet<string>>(new Set());

  /** Signed links differ in every reply. Keeping the old ones while they work stops the video from reloading. */
  const keepLinks = useCallback((story: Story, fresh = false): Story => {
    const old = links.current;
    const valid = !fresh && old.media?.video && Date.now() - old.at < (old.media.expires_in - 120) * 1000;
    if (valid) return { ...story, media: { ...old.media!, frames: { ...story.media.frames, ...old.media!.frames } } };
    links.current = { at: Date.now(), media: story.media };
    return story;
  }, []);

  const query = useQuery({ queryKey: key, enabled, queryFn: async () => keepLinks(await getStory(id)) });

  const mutation = useMutation({
    networkMode: "always", // offline, say so at once instead of waiting silently
    mutationFn: (change: Change) => {
      const base = cache.getQueryData<Story>(key)!;
      return changeStory(id, base.version, change, crypto.randomUUID());
    },
    onMutate: async (change) => {
      await cache.cancelQueries({ queryKey: key });
      const before = cache.getQueryData<Story>(key);
      if (before) cache.setQueryData(key, preview(before, change));
      setNotice(undefined);
      return { before };
    },
    onSuccess: (story, change, context) => {
      const was = new Map(context.before?.additions.map((a) => [a.id, JSON.stringify([a.name, a.amount, a.start])]));
      setChanged(new Set(story.additions.filter((a) => was.get(a.id) !== JSON.stringify([a.name, a.amount, a.start]))
        .map((a) => a.id)));
      cache.setQueryData(key, keepLinks(story));
      const last = story.history.entries[story.history.applied - 1]?.text;
      setNotice(change.action === "undo" ? { text: "Undone." } : change.action === "redo" ? { text: "Done again." }
        : change.action === "restore" ? { text: "Went back to that version." }
          : { text: `Saved. ${last ?? ""}`, undo: true });
    },
    onError: (error, change, context) => {
      if (error instanceof RecipeApiError && error.story) {
        cache.setQueryData(key, keepLinks(error.story));
        setNotice({ text: error.message, retry: change });
        return;
      }
      if (context?.before) cache.setQueryData(key, context.before);
      setNotice({ text: error.message, retry: error instanceof RecipeApiError && error.status < 500 ? undefined : change });
    },
  });

  const refreshLinks = useCallback(async () => {
    const story = await getStory(id);
    cache.setQueryData(["story", id], keepLinks(story, true));
  }, [cache, id, keepLinks]);

  return {
    query, notice, changed, refreshLinks,
    saving: mutation.isPending,
    dismiss: () => setNotice(undefined),
    /** Resolves to true once the change is stored. Failures are shown as a notice. */
    change: (change: Change) => mutation.mutateAsync(change).then(() => true, () => false),
  };
}

export type StoryControls = ReturnType<typeof useStory>;
