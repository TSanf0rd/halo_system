import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

// Mirrors `frontend/src/components/ui/input.tsx` (shadcn New York Input) so the
// patient_notes textarea matches every other field. Drop `h-9`, keep
// `min-h-[80px]`, and omit input-only `file:*` classes.
const TEXTAREA_CLASSES =
  'flex min-h-[80px] w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50';

export default function Register() {
  return (
    <section className="mx-auto max-w-md space-y-4 py-12">
      <Card>
        <CardHeader>
          <h1 className="text-2xl font-semibold leading-none tracking-tight">
            Create account
          </h1>
          <CardDescription>
            Set up the patient record and primary login. Caretaker fields are
            optional.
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
                placeholder="you@example.com"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                name="password"
                type="password"
                autoComplete="new-password"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_name">Patient name</Label>
              <Input id="patient_name" name="patient_name" type="text" required />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_age">Patient age</Label>
              <Input
                id="patient_age"
                name="patient_age"
                type="number"
                min={0}
                inputMode="numeric"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_diagnosis_stage">Patient diagnosis stage</Label>
              <Input
                id="patient_diagnosis_stage"
                name="patient_diagnosis_stage"
                type="text"
                placeholder="e.g. early, moderate, advanced"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="patient_notes">Patient notes</Label>
              <textarea
                id="patient_notes"
                name="patient_notes"
                rows={4}
                className={TEXTAREA_CLASSES}
                placeholder="Triggers, routines, anything a caretaker should know."
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="caretaker_name">Caretaker name (optional)</Label>
              <Input id="caretaker_name" name="caretaker_name" type="text" />
            </div>

            <div className="space-y-2">
              <Label htmlFor="caretaker_email">Caretaker email (optional)</Label>
              <Input
                id="caretaker_email"
                name="caretaker_email"
                type="email"
              />
            </div>

            <Button type="submit" className="w-full">
              Create account
            </Button>
          </form>
        </CardContent>
      </Card>

      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link to="/login" className="font-medium text-foreground underline-offset-4 hover:underline">
          Log in
        </Link>
      </p>
    </section>
  );
}
