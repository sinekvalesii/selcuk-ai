import Generator from "@/components/Generator";

export default async function VideoPage({ searchParams }: { searchParams: Promise<{ prompt?: string }> }) {
  const { prompt } = await searchParams;
  return <Generator kind="video" initialPrompt={prompt ?? ""} />;
}
