import { Link, useParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { getMockData, type MockAnchor, type MockTag } from '@/mocks/data';

function formatDate(iso: string): string {
  // Locale date — tests can assert on row labels rather than the formatted
  // date, so any sensible format is fine here.
  const d = new Date(iso);
  return Number.isNaN(d.valueOf()) ? iso : d.toLocaleDateString();
}

export default function ClientPortal() {
  const { accountId } = useParams<{ accountId: string }>();
  // `getMockData` never throws — unknown/undefined ids fall through to the
  // safe empty shape. That's what makes this page robust to the navbar
  // forwarding arbitrary `useParams()` values.
  const { tags, anchors } = getMockData(accountId);
  const safeAccountId = accountId ?? '';

  return (
    <section className="space-y-12">
      <TagsSection tags={tags} accountId={safeAccountId} />
      <AnchorsSection anchors={anchors} accountId={safeAccountId} />
    </section>
  );
}

function TagsSection({
  tags,
  accountId,
}: {
  tags: MockTag[];
  accountId: string;
}) {
  const newTagHref = `/accounts/${accountId}/tags/new`;
  return (
    <div>
      <SectionHeader
        title="Tags"
        actionLabel="Add tag"
        actionHref={newTagHref}
      />
      {tags.length === 0 ? (
        <EmptyState
          title="No tags yet"
          description="Tags are small devices worn by the patient. Add your first one to get started."
          ctaLabel="Add your first tag"
          ctaHref={newTagHref}
        />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Label</TableHead>
              <TableHead>Hardware ID</TableHead>
              <TableHead>Created</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {tags.map((tag) => (
              <TableRow key={tag.id}>
                <TableCell className="font-medium">{tag.label}</TableCell>
                <TableCell>
                  {tag.hardware_id ?? (
                    <span className="text-muted-foreground">—</span>
                  )}
                </TableCell>
                <TableCell>{formatDate(tag.created_at)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

function AnchorsSection({
  anchors,
  accountId,
}: {
  anchors: MockAnchor[];
  accountId: string;
}) {
  const newAnchorHref = `/accounts/${accountId}/anchors/new`;
  return (
    <div>
      <SectionHeader
        title="Anchors"
        actionLabel="Add anchor"
        actionHref={newAnchorHref}
      />
      {anchors.length === 0 ? (
        <EmptyState
          title="No anchors yet"
          description="Anchors are stationary receivers that monitor nearby tags. Add your first one to get started."
          ctaLabel="Add your first anchor"
          ctaHref={newAnchorHref}
        />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Label</TableHead>
              <TableHead>Visibility</TableHead>
              <TableHead>Owner</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {anchors.map((anchor) => (
              <TableRow key={anchor.id}>
                <TableCell className="font-medium">{anchor.label}</TableCell>
                <TableCell className="capitalize">{anchor.visibility}</TableCell>
                <TableCell>
                  {anchor.owner_account_id === accountId ? (
                    'you'
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

function SectionHeader({
  title,
  actionLabel,
  actionHref,
}: {
  title: string;
  actionLabel: string;
  actionHref: string;
}) {
  return (
    <div className="mb-4 flex items-center justify-between">
      <h2 className="text-2xl font-semibold">{title}</h2>
      {/* `asChild` makes shadcn render the child element with button styling —
          we get a single <a> styled as a button, not a <button> wrapping <a>. */}
      <Button asChild variant="outline">
        <Link to={actionHref}>{actionLabel}</Link>
      </Button>
    </div>
  );
}

function EmptyState({
  title,
  description,
  ctaLabel,
  ctaHref,
}: {
  title: string;
  description: string;
  ctaLabel: string;
  ctaHref: string;
}) {
  return (
    <Card className="mx-auto max-w-md">
      <CardHeader className="items-center text-center">
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="flex justify-center">
        <Button asChild>
          <Link to={ctaHref}>{ctaLabel}</Link>
        </Button>
      </CardContent>
    </Card>
  );
}
