export interface GpuStats {
  name: string;
  vram_total_mb: number;
  vram_free_mb: number;
}

export interface HealthInfo {
  status: string;
  version: string;
  orchestrator: string;
  ollama_ok: boolean;
  ollama_host?: string;
  comfyui_ok: boolean;
  wan22_ok?: boolean;
  db_ok: boolean;
  redis_ok: boolean;
  s3_ok?: boolean;
  gpu?: GpuStats | null;
  disk_free_gb?: number;
  models: string[];
  active_job_id: string | null;
  queue_size: number;
}

export interface PresetInfo {
  name: string;
  description: string;
  width: number;
  height: number;
  fps: number;
  duration: number;
  default_model: string;
  default_engine?: string;
}

export interface EngineInfo {
  id: string;
  label: string;
  description: string;
  ready?: boolean;
}

export interface VoiceInfo {
  id: string;
  label: string;
}

export interface Beat {
  id?: string;
  beat_index: number;
  heading?: string;
  caption?: string;
  image_prompt?: string;
  motion_prompt?: string;
  duration_sec?: number | null;
  image_file?: string | null;
  clip_file?: string | null;
  qa_pass?: boolean | null;
  qa_reason?: string | null;
  attempts?: number;
}

export interface Storyboard {
  title?: string;
  youtube_title?: string;
  youtube_description?: string;
  youtube_tags?: string[];
  accent?: string;
  bg?: string;
  beats?: Array<{
    heading?: string;
    caption?: string;
    image_prompt?: string;
    motion_prompt?: string;
  }>;
}

export interface Job {
  id: string;
  prompt: string;
  title?: string | null;
  character_id?: string | null;
  character?: string | null;
  preset: string;
  engine?: string;
  model: string;
  duration: number;
  width: number;
  height: number;
  fps: number;
  voice: boolean;
  voice_name?: string | null;
  captions: boolean;
  music: boolean;
  music_track?: string | null;
  qa_check: boolean;
  status: string;
  progress?: number;
  stage?: string | null;
  output_file?: string | null;
  output_url?: string | null;
  thumbnail_url?: string | null;
  s3_video_key?: string | null;
  s3_thumb_key?: string | null;
  size_bytes?: number | null;
  storyboard?: Storyboard | null;
  beats?: Beat[];
  logs: string[];
  error?: string | null;
  created_at: number;
  updated_at: number;
}

export interface Character {
  id: string;
  name: string;
  description: string;
  style_hint?: string | null;
  created_at: number;
}

export interface MusicTrack {
  name: string;
  size_bytes: number;
  url: string;
}
