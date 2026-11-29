"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import ControlBar from "@/components/ControlBar";
import DataTable from "@/components/DataTable";
import { usePickingListStore } from "@/lib/store";

export default function PreviewPage() {
  const rows = usePickingListStore((s) => s.rows);
  const hasHydrated = usePickingListStore((s) => s.hasHydrated);
  const router = useRouter();

  useEffect(() => {
    // Redirect to home only after sessionStorage hydration completes and rows are still empty
    if (hasHydrated && rows.length === 0) {
      router.replace("/");
    }
  }, [hasHydrated, rows, router]);

  if (!hasHydrated || rows.length === 0) {
    return null;
  }

  return (
    <div style={{
      minHeight: "100vh",
      padding: "40px 20px",
    }}>
      <ControlBar />
      <div className="paper">
        <DataTable rows={rows} />
      </div>
    </div>
  );
}
