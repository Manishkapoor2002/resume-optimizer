import * as React from "react";
import { apiClient } from "@/lib/api";

export function useAuthenticatedMediaUrl(url: string | null, enabled = true): string | null {
  const isCrossOrigin = apiClient.isCrossOrigin();
  const [blobUrl, setBlobUrl] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!enabled || !url || !isCrossOrigin) {
      setBlobUrl(null);
      return;
    }

    let cancelled = false;
    let createdUrl: string | null = null;

    void apiClient
      .fetchBlobUrl(url)
      .then((nextUrl) => {
        if (cancelled) {
          URL.revokeObjectURL(nextUrl);
          return;
        }
        createdUrl = nextUrl;
        setBlobUrl(nextUrl);
      })
      .catch(() => {
        if (!cancelled) {
          setBlobUrl(null);
        }
      });

    return () => {
      cancelled = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [url, enabled, isCrossOrigin]);

  if (!enabled || !url) {
    return null;
  }
  return isCrossOrigin ? blobUrl : url;
}
