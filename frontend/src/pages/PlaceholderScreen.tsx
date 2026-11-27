import React from "react";

export function PlaceholderScreen({ title, description }: { title: string; description: string }) {
  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2">
      <h1 className="text-lg font-bold text-slate-900">{title}</h1>
      <p className="text-xs text-slate-600">{description}</p>
    </div>
  );
}
