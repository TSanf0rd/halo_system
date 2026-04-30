import { Link, useParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';

export default function NewAnchor() {
  const { accountId } = useParams<{ accountId: string }>();
  // `accountId` is a route param — fall back to '' so the cancel link is
  // still well-formed if the param is somehow missing. The route definition
  // in App.tsx requires it, so this branch is defensive only.
  const portalHref = `/accounts/${accountId ?? ''}/portal`;

  return (
    <section className="mx-auto max-w-md space-y-4 py-12">
      <h1 className="text-2xl font-semibold mb-6">Register a new anchor</h1>
      <Card>
        <CardHeader>
          <CardDescription>
            Anchors are stationary receivers that monitor nearby tags. Public
            anchors are visible to every account; private anchors only to
            yours.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="label">Label</Label>
              <Input id="label" name="label" type="text" required />
            </div>

            <div className="space-y-2">
              <Label>Visibility</Label>
              <RadioGroup name="visibility" defaultValue="public">
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="public" id="visibility-public" />
                  <Label htmlFor="visibility-public" className="font-normal">
                    Public
                  </Label>
                </div>
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="private" id="visibility-private" />
                  <Label htmlFor="visibility-private" className="font-normal">
                    Private
                  </Label>
                </div>
              </RadioGroup>
            </div>

            <div className="flex flex-col gap-2 pt-2">
              <Button type="submit" className="w-full">
                Create anchor
              </Button>
              {/* `asChild` renders the Link as a single <a> styled as a ghost
                  button — correct accessibility, no nested interactives. */}
              <Button asChild variant="ghost" className="w-full">
                <Link to={portalHref}>Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </section>
  );
}
