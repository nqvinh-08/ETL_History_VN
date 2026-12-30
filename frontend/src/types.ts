export type QueryValue = string | number | undefined;
export type Query = Record<string, QueryValue>;

export interface PageResult<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type RecordItem = Record<string, unknown> & {
  id?: string | number;
  code?: string;
  title?: string;
  name?: string;
  summary?: string;
};

export interface DashboardStats {
  events: number;
  figures: number;
  places: number;
  sources: number;
}

export interface MapMarker {
  place_id: string | number;
  name: string;
  latitude: number;
  longitude: number;
  event_count: number;
  region?: string | null;
  location_note?: string | null;
  citations?: {
    source_id: number;
    title: string;
    file_page: number | null;
    printed_page: number | null;
    quote_text: string | null;
  }[];
}

export interface HistoricalPeriod {
  id: number;
  name: string;
  start_year: number;
  end_year: number;
  sort_order: number;
}

export type ContentWorkflowState =
  | 'Draft'
  | 'Submitted'
  | 'In review'
  | 'Approved'
  | 'Rejected'
  | 'Published'
  | 'Archived';

export interface ContentDraft {
  id: number;
  target_type: 'event' | 'figure';
  target_key: string;
  source_chapter: string;
  status: string;
  workflow_state: ContentWorkflowState;
  submitted_by: number | null;
  reviewer_id: number | null;
  created_at: string;
  submitted_at: string | null;
  reviewed_at: string | null;
  published_at: string | null;
}

export interface ContentDraftDetail extends ContentDraft {
  content_json: unknown;
  claims: {
    section: string;
    sequence_no: number;
    claim_text: string;
    citations: {
      source_id: number;
      source_title: string;
      document_id: number;
      file_page: number;
      printed_page: number | null;
      source_quote: string;
    }[];
  }[];
}

export interface ContentWorkflowHistory {
  id: number;
  actor_id: number | null;
  username: string | null;
  from_state: ContentWorkflowState | null;
  to_state: ContentWorkflowState;
  note: string | null;
  created_at: string;
}

export interface AdminUserRecord {
  id: number;
  username: string;
  display_name: string;
  email: string | null;
  role: 'super_admin' | 'admin' | 'editor' | 'viewer';
  is_active: boolean;
  created_at: string;
  updated_at: string;
  last_login_at: string | null;
}

export interface SearchItem {
  type: string;
  id: string | number;
  title: string;
  summary?: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user?: {
    id: string | number;
    username: string;
    display_name: string;
    role: 'super_admin' | 'admin' | 'editor' | 'viewer';
  };
}

export interface QuizOptionPublic {
  id: number;
  text: string;
}

export interface QuizQuestionPublic {
  id: number;
  prompt: string;
  options: QuizOptionPublic[];
  citations: unknown[];
}

export interface QuizSummary {
  id: number;
  title: string;
  difficulty?: string | null;
  topic?: string | null;
  status: 'published';
}

export interface QuizDetail extends QuizSummary {
  questions: QuizQuestionPublic[];
}

export interface QuizAttemptStart {
  attempt_id: number;
  attempt_token: string;
  quiz_version_id: number;
  deadline_at: string | null;
}

export interface QuizAttemptAnswer {
  question_id: number;
  option_ids: number[];
}
