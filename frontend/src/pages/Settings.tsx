import { useParams } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { getMockData } from '@/mocks/data';

// Mirrors `frontend/src/components/ui/input.tsx` (shadcn New York Input) so the
// patient_notes textarea matches every other field. Drop `h-9`, keep
// `min-h-[80px]`, and omit input-only `file:*` classes. Identical to the
// constant in Register.tsx — kept inline (not extracted to a helper) so each
// page is a single self-contained file matching the mockup-pages convention.
const TEXTAREA_CLASSES =
  'flex min-h-[80px] w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50';

export default function Settings() {
  const { accountId } = useParams<{ accountId: string }>();
  // `getMockData` never throws — unknown/undefined ids fall back to a
  // synthesised empty Account so the form still renders (with empty
  // defaultValues) for arbitrary URLs.
  const { account } = getMockData(accountId);

  return (
    <section className="mx-auto max-w-2xl space-y-4 py-12">
      <Card>
        <CardHeader>
          <h1 className="text-2xl font-semibold leading-none tracking-tight">
            Settings
          </h1>
          <CardDescription>
            Edit the patient record and caretaker contact info.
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
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                defaultValue={account.email}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_name">Patient name</Label>
              <Input
                id="patient_name"
                name="patient_name"
                type="text"
                defaultValue={account.patient_name}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_age">Patient age</Label>
              <Input
                id="patient_age"
                name="patient_age"
                type="number"
                min={0}
                inputMode="numeric"
                defaultValue={account.patient_age}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_diagnosis_stage">
                Patient diagnosis stage
              </Label>
              <Input
                id="patient_diagnosis_stage"
                name="patient_diagnosis_stage"
                type="text"
                defaultValue={account.patient_diagnosis_stage}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_notes">Patient notes</Label>
              <textarea
                id="patient_notes"
                name="patient_notes"
                rows={4}
                className={TEXTAREA_CLASSES}
                defaultValue={account.patient_notes}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="caretaker_name">Caretaker name (optional)</Label>
              <Input
                id="caretaker_name"
                name="caretaker_name"
                type="text"
                defaultValue={account.caretaker_name ?? ''}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="caretaker_email">
                Caretaker email (optional)
              </Label>
              <Input
                id="caretaker_email"
                name="caretaker_email"
                type="email"
                defaultValue={account.caretaker_email ?? ''}
              />
            </div>

            <Button type="submit" className="w-full">
              Save changes
            </Button>
          </form>
        </CardContent>
      </Card>
    </section>
  );
}
