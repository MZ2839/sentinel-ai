/** Everything the pages read or change, and how often it is read again. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { get, getText, post } from "./client";
import type {
  Decision,
  IncidentCreate,
  IncidentEventOut,
  IncidentOut,
  IncidentPage,
  IncidentStatus,
  InvestigationDetail,
  InvestigationOut,
  RemediationOut,
  ServiceOut,
  UserOut,
} from "./schema";

const WATCHING_MS = 2_000;
const RESTING_MS = 15_000;

/** While Sentinel works on an incident, news comes every few seconds. Otherwise a person makes it. */
const WORKING: IncidentStatus[] = [
  "investigating",
  "awaiting_approval",
  "remediating",
  "verifying",
];

export const howOften = (status: IncidentStatus | undefined): number =>
  status && WORKING.includes(status) ? WATCHING_MS : RESTING_MS;

export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: () => get<UserOut>("/auth/me"), staleTime: 60_000 });

export function useLogIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) => post<UserOut>("/auth/login", body),
    onSuccess: (user) => {
      // If an earlier login ended by itself, what that person had open is still here.
      client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== "me" });
      client.setQueryData(["me"], user);
    },
  });
}

export function useLogOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post<void>("/auth/logout"),
    // Nothing that this person could see may stay for the next one.
    onSettled: () => {
      client.clear();
      window.location.assign("/");
    },
  });
}

export const PAGE_SIZE = 25;

export const useIncidents = (status: string, search: string, page: number) =>
  useQuery({
    queryKey: ["incidents", status, search, page],
    queryFn: () => {
      const query = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(page * PAGE_SIZE),
      });
      if (status) query.append("status", status);
      if (search) query.append("search", search);
      return get<IncidentPage>(`/incidents?${query}`);
    },
    refetchInterval: RESTING_MS,
    placeholderData: (previous) => previous,
  });

export const useServices = () =>
  useQuery({
    queryKey: ["services"],
    queryFn: () => get<ServiceOut[]>("/services"),
    staleTime: Number.POSITIVE_INFINITY,
  });

export function useReportIncident() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: IncidentCreate) => post<IncidentOut>("/incidents", body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["incidents"] }),
  });
}

export const useIncident = (id: string) =>
  useQuery({
    queryKey: ["incident", id],
    queryFn: () => get<IncidentOut>(`/incidents/${id}`),
    refetchInterval: (query) => howOften(query.state.data?.status),
  });

/**
 * Reads every part of an incident again as soon as the incident itself has changed. Without this, a
 * resolved incident would show a repair that still waits, because the pace drops at that moment.
 */
export function useFreshParts(id: string, updatedAt: string | undefined) {
  const client = useQueryClient();
  const seen = useRef<string>(undefined);
  useEffect(() => {
    if (seen.current && updatedAt && seen.current !== updatedAt) {
      client.invalidateQueries({
        queryKey: ["incident", id],
        predicate: ({ queryKey }) => queryKey.length > 2, // the incident itself is new already
      });
    }
    seen.current = updatedAt;
  }, [client, id, updatedAt]);
}

/** The parts of one incident. They change together, so they are read at the same pace. */
export const useEvents = (id: string, every: number) =>
  useQuery({
    queryKey: ["incident", id, "events"],
    queryFn: () => get<IncidentEventOut[]>(`/incidents/${id}/events`),
    refetchInterval: every,
  });

export const useInvestigations = (id: string, every: number) =>
  useQuery({
    queryKey: ["incident", id, "investigations"],
    queryFn: () => get<InvestigationOut[]>(`/incidents/${id}/investigations`),
    refetchInterval: every,
  });

export const useInvestigation = (incidentId: string, id: string | undefined, every: number) =>
  useQuery({
    queryKey: ["incident", incidentId, "investigation", id],
    queryFn: () => get<InvestigationDetail>(`/investigations/${id}`),
    enabled: id !== undefined,
    // A finished investigation never changes.
    refetchInterval: (query) => (query.state.data?.finished_at ? false : every),
  });

export const useRepairs = (id: string, every: number) =>
  useQuery({
    queryKey: ["incident", id, "repairs"],
    queryFn: () => get<RemediationOut[]>(`/incidents/${id}/remediations`),
    refetchInterval: every,
  });

export const useReport = (id: string, open: boolean) =>
  useQuery({
    queryKey: ["incident", id, "report"],
    queryFn: () => getText(`/incidents/${id}/report`),
    enabled: open,
  });

/** Any change to an incident is followed by reading all of its parts again. */
function useChange<T, R>(id: string, change: (value: T) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    // After an error too. Someone else may have changed it first, and this shows what they did.
    onSettled: () => client.invalidateQueries({ queryKey: ["incident", id] }),
  });
}

export const useInvestigate = (id: string) =>
  useChange(id, () => post<InvestigationOut>(`/incidents/${id}/investigations`));

export const useMove = (id: string) =>
  useChange(id, (body: { status: IncidentStatus; version: number; note?: string }) =>
    post<IncidentOut>(`/incidents/${id}/transitions`, body),
  );

/** The hash proves which request the person read. If it has changed since, the API refuses. */
export const useDecide = (id: string) =>
  useChange(
    id,
    ({ request, decision, note }: { request: RemediationOut; decision: Decision; note: string }) =>
      post<RemediationOut>(`/remediations/${request.id}/decision`, {
        decision,
        request_hash: request.request_hash,
        ...(note ? { note } : {}),
      }),
  );
