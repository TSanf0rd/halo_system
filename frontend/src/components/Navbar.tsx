import { Link, useMatch } from 'react-router-dom';
import { Button } from './ui/button';

export default function Navbar() {
  // Match captures `accountId` only when the URL is actually an account-scoped
  // route. Falls back to marketing nav for non-account URLs and for
  // account-shaped URLs that miss the segment (e.g. /accounts or
  // /accounts/acc-1/bogus that fall through to the 404 catch-all). This keeps
  // app-nav links from rendering with an empty accountId.
  const match = useMatch('/accounts/:accountId/*');
  const accountId = match?.params.accountId;

  return (
    <nav className="border-b">
      <div className="container mx-auto flex h-14 items-center justify-between px-4">
        <Link to="/" className="text-lg font-semibold tracking-tight">
          HALO
        </Link>
        {accountId ? <AppNavLinks accountId={accountId} /> : <MarketingNavLinks />}
      </div>
    </nav>
  );
}

function MarketingNavLinks() {
  return (
    <div className="flex items-center gap-1">
      <Button asChild variant="ghost">
        <Link to="/login">Login</Link>
      </Button>
      <Button asChild variant="ghost">
        <Link to="/register">Register</Link>
      </Button>
    </div>
  );
}

function AppNavLinks({ accountId }: { accountId: string }) {
  const base = `/accounts/${accountId}`;
  return (
    <div className="flex items-center gap-1">
      <Button asChild variant="ghost">
        <Link to={`${base}/portal`}>Portal</Link>
      </Button>
      <Button asChild variant="ghost">
        <Link to={`${base}/settings`}>Settings</Link>
      </Button>
      <Button asChild variant="ghost">
        <Link to="/">Logout</Link>
      </Button>
    </div>
  );
}
