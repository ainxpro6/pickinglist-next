"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { PickingListRow } from "./types";

interface PickingListStore {
  rows: PickingListRow[];
  hasHydrated: boolean;
  setRows: (rows: PickingListRow[]) => void;
  clearRows: () => void;
  setHasHydrated: (state: boolean) => void;
}

export const usePickingListStore = create<PickingListStore>()(
  persist(
    (set) => ({
      rows: [],
      hasHydrated: false,
      setRows: (rows) => set({ rows }),
      clearRows: () => set({ rows: [] }),
      setHasHydrated: (state) => set({ hasHydrated: state }),
    }),
    {
      name: "picking-list-storage",
      storage: createJSONStorage(() => sessionStorage),
      partialize: (state) => ({ rows: state.rows }),
      onRehydrateStorage: () => (state) => {
        state?.setHasHydrated(true);
      },
    }
  )
);
