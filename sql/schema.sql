-- Ejecutar con: python -m scripts.setup_db   (o pegarlo en el SQL Editor de Supabase)
create extension if not exists vector;

-- Base de conocimiento (RAG)
create table if not exists documents (
  id bigserial primary key,
  source text not null,
  page int not null,
  chunk_idx int not null,
  content text not null,
  embedding vector(768) not null,
  unique (source, page, chunk_idx)
);
create index if not exists documents_embedding_idx
  on documents using hnsw (embedding vector_cosine_ops);

-- Sin políticas: la API pública de Supabase (clave anon) no puede leer esta tabla.
alter table documents enable row level security;

-- Conversaciones de cada usuario (el id de la fila es el thread_id del checkpointer)
create table if not exists conversations (
  id uuid primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default 'Nueva conversación',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists conversations_user_idx on conversations (user_id, updated_at desc);

alter table conversations enable row level security;
drop policy if exists "conversaciones propias" on conversations;
create policy "conversaciones propias" on conversations
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
