"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchWasteRules } from "@/lib/api";
import type {
  WasteCategoryId,
  WasteCategoryRule,
  WasteRulesConfig,
} from "@/types/ecovision";

interface UseWasteRulesResult {
  rules: WasteRulesConfig | null;
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  loading: boolean;
  error: string | null;
  reload: () => Promise<void>;
}

export function useWasteRules(): UseWasteRulesResult {
  const [rules, setRules] = useState<WasteRulesConfig | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchWasteRules();
      setRules(data);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Error desconocido al cargar waste_rules.json";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchWasteRules()
      .then((data) => {
        if (!active) return;
        setRules(data);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        const message =
          err instanceof Error
            ? err.message
            : "Error desconocido al cargar waste_rules.json";
        setError(message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const categoryMap = useMemo(() => {
    if (!rules) return {};
    const map: Partial<Record<WasteCategoryId, WasteCategoryRule>> = {};
    for (const category of rules.categories) {
      map[category.id] = category;
    }
    return map;
  }, [rules]);

  return { rules, categoryMap, loading, error, reload };
}
