import { useQuery } from "@tanstack/react-query";
import { fetchHomeOverview } from "../api/client";

export function useHomeOverview() {
  return useQuery({ queryKey: ["home-overview"], queryFn: fetchHomeOverview });
}
