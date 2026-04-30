import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Home from './pages/Home';
import Login from './pages/Login';
import Register from './pages/Register';
import ClientPortal from './pages/ClientPortal';
import Settings from './pages/Settings';
import NewTag from './pages/NewTag';
import NewAnchor from './pages/NewAnchor';
import NotFound from './pages/NotFound';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/accounts/:accountId/portal" element={<ClientPortal />} />
          <Route path="/accounts/:accountId/settings" element={<Settings />} />
          <Route path="/accounts/:accountId/tags/new" element={<NewTag />} />
          <Route path="/accounts/:accountId/anchors/new" element={<NewAnchor />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
