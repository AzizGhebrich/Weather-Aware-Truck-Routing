/** Shapes returned by POST /api/routes/plan (snake_case, as the API sends them). */

export type RiskLevel = 0 | 1 | 2 | 3 | 4;
export type LatLngTuple = [number, number];
export type IntervalMiles = 10 | 25 | 50;

/** Which checkpoint is highlighted on the map and in the table. */
export interface CheckpointFocus {
  routeId: string;
  index: number;
}

export interface LatLon {
  lat: number;
  lon: number;
}

/** A city, county or state suggested while typing (Photon, through the backend). */
export interface PlaceSuggestion extends LatLon {
  label: string; // "Columbus, Ohio"
  detail: string; // "City · Franklin County · United States"
  kind: string;
}

/** What a place input holds: the text, plus exact coordinates once a suggestion is picked. */
export interface PlaceValue {
  text: string;
  point: LatLon | null;
}

export interface PlanRequest {
  origin: string;
  destination: string;
  origin_point?: LatLon;
  destination_point?: LatLon;
  departure: string; // ISO 8601
  load_lb: number;
  interval_miles: IntervalMiles;
}

export interface Place {
  name: string;
  lat: number;
  lon: number;
}

export interface RiskFactors {
  wind: RiskLevel;
  rain: RiskLevel;
  snow: RiskLevel;
  load: RiskLevel; // level forced by the load rule alone (0 = no effect)
}

export interface Checkpoint {
  lat: number;
  lon: number;
  mile: number;
  segment_miles: number;
  eta: string;
  forecast_time: string;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  level: RiskLevel;
  level_label: string;
  reasons: string[];
  factors: RiskFactors;
}

export interface RouteSummary {
  distance_miles: number;
  duration_s: number;
  arrival: string;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  avg_risk: number;
  max_level: RiskLevel;
  checkpoint_count: number;
}

export interface RouteResult {
  id: string;
  label: string;
  via_detour: boolean;
  geometry: LatLngTuple[];
  summary: RouteSummary;
  checkpoints: Checkpoint[];
}

export interface HeatmapData {
  points: LatLngTuple[];
  spacing_miles: number;
  cell_deg: [number, number]; // [height, width] of one grid cell in degrees
  hours: string[];
  levels: RiskLevel[][]; // levels[hourIndex][pointIndex]
}

export interface PlanResponse {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_miles: number;
  routes: RouteResult[];
  recommended_id: string;
  recommendation_reason: string;
  heatmap: HeatmapData;
  warnings: string[];
}
