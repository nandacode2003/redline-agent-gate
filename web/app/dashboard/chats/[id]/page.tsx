import type { Metadata } from 'next';
import ChatPage from '@/components/ChatPage';
import { snapshot } from '@/lib/data';

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => Object.keys(snapshot.chats).map(id => ({ id }));
export const generateMetadata = async ({ params }: Props): Promise<Metadata> => ({ title: `Chat retail-${(await params).id}` });

export default async function OneChat({ params }: Props) {
  return <ChatPage id={(await params).id} />;
}
