import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';

export function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: 60_000 });
}

export function useHealth() {
  return useQuery({ queryKey: ['health'], queryFn: api.health, staleTime: 15_000 });
}

export function useStations() {
  return useQuery({ queryKey: ['stations'], queryFn: api.stations, staleTime: 300_000 });
}

export function useJourneys() {
  return useQuery({
    queryKey: ['journeys'],
    queryFn: api.listJourneys,
    refetchInterval: 8_000,
    refetchIntervalInBackground: false,
  });
}

export function useAssessment(journeyId: string | undefined) {
  return useQuery({
    queryKey: ['assessment', journeyId],
    queryFn: () => api.getAssessment(journeyId!),
    enabled: Boolean(journeyId),
    refetchInterval: 4_000,
    refetchIntervalInBackground: false,
  });
}

export function useAlerts(unreadOnly = false) {
  return useQuery({
    queryKey: ['alerts', unreadOnly ? 'unread' : 'all'],
    queryFn: () => api.listAlerts(unreadOnly),
    refetchInterval: 5_000,
    refetchIntervalInBackground: false,
  });
}
