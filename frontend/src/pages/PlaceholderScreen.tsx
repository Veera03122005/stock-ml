import React from "react";

export function PlaceholderScreen({ title, description }: { title: string; description: string }) {
  return (
    <div className="ss-card space-y-2">
      <h1 className="ss-page-title">{title}</h1>
      <p className="text-xs text-muted">{description}</p>
    </div>
  );
}
