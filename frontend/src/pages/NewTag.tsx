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

export default function NewTag() {
  const { accountId } = useParams<{ accountId: string }>();
  // `accountId` is a route param — fall back to '' so the cancel link is
  // still well-formed if the param is somehow missing. The route definition
  // in App.tsx requires it, so this branch is defensive only.
  const portalHref = `/accounts/${accountId ?? ''}/portal`;

  return (
    <section className="mx-auto max-w-md space-y-4 py-12">
      <h1 className="text-2xl font-semibold mb-6">Register a new tag</h1>
      <Card>
        <CardHeader>
          <CardDescription>
            Tags are small devices worn by the patient. Give it a label and,
            optionally, the hardware identifier printed on the device.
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
              <Label htmlFor="hardware_id">
                Hardware ID{' '}
                <span className="text-muted-foreground">(optional)</span>
              </Label>
              <Input
                id="hardware_id"
                name="hardware_id"
                type="number"
                min={0}
                inputMode="numeric"
              />
            </div>

            <div className="flex flex-col gap-2 pt-2">
              <Button type="submit" className="w-full">
                Create tag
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
