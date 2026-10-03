import { create } from "zustand";
import type { FormulaModel, ValidateResult, DatasetPreview } from "./pipelineStore";

const STORAGE_KEY = "physigen_history_v1";

export interface HistoryRecord {
  id: string;
  timestamp: number;
  scenario: string;
  target: string;
  samples: number;
  noise_level: number;
  rf_r2: number | null;
  passed: boolean;
  formula: FormulaModel | null;
  validateResult: ValidateResult | null;
  datasetPreview: DatasetPreview | null;
}

interface HistoryStore {
  history: HistoryRecord[];
  isSidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  toggleSidebar: () => void;
  addRecord: (record: Omit<HistoryRecord, "id" | "timestamp"> & { id?: string }) => void;
  removeRecord: (id: string) => void;
  clearHistory: () => void;
}

function loadFromStorage(): HistoryRecord[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    return JSON.parse(raw);
  } catch (err) {
    console.warn("Failed to read simulation history from localStorage:", err);
    return [];
  }
}

function saveToStorage(records: HistoryRecord[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(records));
  } catch (err) {
    console.warn("Failed to write simulation history to localStorage:", err);
  }
}

export const useHistoryStore = create<HistoryStore>((set, get) => ({
  history: loadFromStorage(),
  isSidebarOpen: false,
  setSidebarOpen: (open: boolean) => set({ isSidebarOpen: open }),
  toggleSidebar: () => set((s) => ({ isSidebarOpen: !s.isSidebarOpen })),

  addRecord: (data) => {
    const newRecord: HistoryRecord = {
      id: data.id || `hist_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
      timestamp: Date.now(),
      scenario: data.scenario,
      target: data.target,
      samples: data.samples,
      noise_level: data.noise_level,
      rf_r2: data.rf_r2,
      passed: data.passed,
      formula: data.formula,
      validateResult: data.validateResult,
      datasetPreview: data.datasetPreview,
    };

    // Avoid duplicate records for the same jobId or identical run
    const filtered = get().history.filter((h) => h.id !== newRecord.id);
    const updated = [newRecord, ...filtered].slice(0, 25); // keep latest 25
    saveToStorage(updated);
    set({ history: updated });
  },

  removeRecord: (id: string) => {
    const updated = get().history.filter((h) => h.id !== id);
    saveToStorage(updated);
    set({ history: updated });
  },

  clearHistory: () => {
    saveToStorage([]);
    set({ history: [] });
  },
}));
