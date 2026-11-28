import React from "react";

export function SkeletonCards({
  count = 3,
  lines = 2,
}: {
  count?: number;
  lines?: number;
}) {
  return (
    <div className="space-y-3" aria-busy="true">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="ss-card space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="ss-skeleton h-4 w-32" />
            <div className="ss-skeleton h-5 w-16 rounded-pill" />
          </div>
          {Array.from({ length: lines }).map((__, lineIdx) => (
            <div
              key={lineIdx}
              className={`ss-skeleton h-3 ${lineIdx === lines - 1 ? "w-2/3" : "w-full"}`}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

export function SkeletonMetricGrid({ count = 4 }: { count?: number }) {
  return (
    <div className={`grid ${count === 3 ? "grid-cols-3" : "grid-cols-2"} gap-2.5`} aria-busy="true">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="ss-card space-y-2">
          <div className="ss-skeleton h-3 w-20" />
          <div className="ss-skeleton h-6 w-24" />
        </div>
      ))}
    </div>
  );
}
