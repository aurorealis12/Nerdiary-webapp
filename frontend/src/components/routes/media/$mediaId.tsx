import { createFileRoute } from '@tanstack/react-router'
import { MediaPage } from '@/components/media/MediaPage'

export const Route = createFileRoute('/media/$mediaId')({
  component: MediaDetailRoute,
});

const MediaDetailRoute = () => {
  const { mediaId } = Route.useParams()
  return <MediaPage mediaId={Number(mediaId)} />
}