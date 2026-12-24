import os
import tempfile
import unittest
from datetime import date
from unittest import mock

import monitor as m

TODAY = date(2026, 12, 24)


def card(ad_id="3601", title="SEO Hilfe gesucht", desc="Für unser Büro", posted="Heute, 10:00",
         category=298, wanted=True):
    tag = "Gesuch" if wanted else "Direkt kaufen"
    return (f'<article data-adid="{ad_id}" data-href="/s-anzeige/x/{ad_id}-{category}-99">'
            f'<span>10115 Mitte</span><span>{posted}</span><h3>{title}</h3>'
            f'<p>{desc}</p><p>50 € VB</p><p><span>{tag}</span></p></article>')


class ReadPage(unittest.TestCase):
    def test_reads_all_fields(self):
        ad = m.parse_page(card(posted="Gestern, 18:16"), TODAY)[0]
        self.assertEqual(ad, {
            "id": "3601", "title": "SEO Hilfe gesucht", "desc": "Für unser Büro", "price": "50 € VB",
            "location": "10115 Mitte", "posted": date(2026, 12, 23), "category": 298, "wanted": True,
            "link": "https://www.kleinanzeigen.de/s-anzeige/x/3601-298-99"})

    def test_reads_full_date(self):
        self.assertEqual(m.parse_page(card(posted="10.03.2025"), TODAY)[0]["posted"], date(2025, 3, 10))

    def test_page_without_ads_is_empty(self):
        self.assertEqual(m.parse_page("<h1>Keine Ergebnisse</h1>", TODAY), [])


class Filter(unittest.TestCase):
    """Real wanted ads seen on 2026-12-24, names removed."""

    def lead(self, title, desc="", **kw):
        return m.is_lead(m.parse_page(card(title=title, desc=desc, **kw), TODAY)[0], TODAY)

    def test_people_looking_for_help_are_leads(self):
        for title, desc in [
            ("Webseite modernisieren und bei Google sichtbar machen", "Hallo, wer kann eine bestehende Website bei Google sichtbar machen"),
            ("SEO-EXPERTE / GOOGLE ADS GESUCHT", "Für unser Unternehmen"),
            ("Freelancer für Google Ads & WordPress-SEO gesucht", "für den Start eines regionalen Online-Portals"),
            ("Profi / Freelancer gesucht Google Ads Werbung Motorrad-Onlineshop", "Freelancer / Profi / Experte für Google Ads"),
            ("Onepage Website erstellen", "wer kann mir helfen eine Website mit Onepage.io zu erstellen??"),
            ("hey __Wer kennt sich ..  MIt SEO aus,...", 'suche einen " SEO - Freak,....'),
            ("seo optemirer backlinks einer der sich gut aus kennt", "Bitte alles melden"),
            ("suche grafiker aus berlin (der mir kleine webseite fertigt", "bitte wirklich nur grafiker aus berlin"),
            ("Suche Webagentur / Webdesigner", "Wir suchen aktuell nach Agenturen"),
            ("Suche Webmaster, Webdesigner, IT für Webprojekte", "Einfache Aufgaben, wie API, CSV Listen einbauen."),
            ("Website Designer HTML Code", "Ich suche jemanden, der Spaß daran hat, 2 Homepage zu generieren"),
            ("WORDPRESS-EXPERTE gesucht", "Benötige von Zeit zu Zeit Hilfe gegen Entgelt"),
            ("Hobbyerfahrener wordpress user gesucht", "wer stellt mir gelegentlich pdfs"),
            ("Online-Shop- & Online-Marketing-Experten gesucht!", "Ich suche eine engagierte Person aus Essen"),
        ]:
            with self.subTest(title):
                self.assertTrue(self.lead(title, desc))

    def test_everyone_else_is_dropped(self):
        for title, desc in [
            # looking for work
            ("SEO- und GEO-Spezialist mit KI sucht Minijob", ""),
            ("SEO-Spezialist sucht 100 % Remote-Job", ""),
            ("Webdesigner & Mediengestalter sucht Nebenjob", "ich bin ausgebildeter Mediengestalter"),
            ("Nebenjob im Webdesign & Online-Marketing", "auf der Suche nach einem Abend- oder Wochenendjob"),
            ("Stellengesuch – Büro | Marketing | Webseiten", "sucht neue berufliche Herausforderung!"),
            ("Programmierer / Entwickler sucht neue Aufträge im Bereich Webentwicklung (Wordpress etc)", ""),
            ("SEO Marketing Manager | Teilzeit / Vollzeit | SEO | KI", ""),
            # employers and partner seekers
            ("Werkstudent (m/w/d) Online-Marketing – SEO & Content", ""),
            ("SEO-Experte sucht Elektroniker als Geschäftspartner", ""),
            ("Co-Founder / Partner für Website-Projekte gesucht", ""),
            # offering services
            ("Website für Ihren Betrieb, ab 300€ | Webdesign", "Ich baue"),
            ("Erstellung von Banner und Flyer Designs sowie auch Websiten", ""),
            ("Büroalltag Flyer Webseiten Dokumentation", "Brauchen Sie Unterstützung im Büroalltag"),
            ("2-Zi-Wohnung Berlin gesucht – biete Website + SEO", ""),
            # shops that need something else
            ("Suche leere Kartons für Onlineshop", ""),
            ("Kleiner Lagerraum für Onlineshop gesucht", ""),
            ("BARF-Manufaktur mit Onlineshop und Website zu verkaufen", ""),
            ("Suche Winterreifen", "Museo Straße"),
        ]:
            with self.subTest(title):
                self.assertFalse(self.lead(title, desc))

    def test_side_job_category_is_dropped(self):
        self.assertFalse(self.lead("Texte schreiben & Homepage-Pflege", category=107))

    def test_offers_are_dropped(self):
        self.assertFalse(self.lead("SEO Hilfe", wanted=False))

    def test_old_ads_are_dropped(self):
        self.assertFalse(self.lead("SEO Hilfe gesucht", posted="10.03.2025"))
        self.assertTrue(self.lead("SEO Hilfe gesucht", posted="01.12.2026"))


class Check(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = m.open_db(os.path.join(folder.name, "seen.db"))
        self.addCleanup(self.db.close)
        self.sent = []

    def check(self, fetch, send=None):
        return m.check(self.db, ["a", "b"], fetch, send or self.sent.append, TODAY)

    def test_ad_found_by_two_searches_is_sent_once(self):
        self.check(lambda q: card())
        self.check(lambda q: card())
        self.assertEqual(len(self.sent), 1)
        for part in ("SEO Hilfe gesucht", "Für unser Büro", "10115 Mitte", "50 € VB", "3601-298-99"):
            self.assertIn(part, self.sent[0])

    def test_failed_send_is_retried_next_time(self):
        def broken(_):
            raise RuntimeError("telegram down")
        with self.assertRaises(RuntimeError):
            self.check(lambda q: card(), broken)
        self.check(lambda q: card())
        self.assertEqual(len(self.sent), 1)

    def test_one_failed_search_does_not_stop_the_others(self):
        def fetch(query):
            if query == "a":
                raise m.requests.ConnectionError("timeout")
            return card()
        self.check(fetch)
        self.assertEqual(len(self.sent), 1)

    def test_no_ads_anywhere_is_an_error(self):
        """Blocked or redesigned site must fail loudly, not look like 'no leads'."""
        with self.assertRaises(SystemExit):
            self.check(lambda q: "<h1>Zugriff verweigert</h1>")


class Main(unittest.TestCase):
    def test_refuses_to_run_on_github_without_secrets(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}, clear=True):
            with self.assertRaises(SystemExit) as error:
                m.main()
        self.assertIn("TELEGRAM_TOKEN", str(error.exception))


if __name__ == "__main__":
    unittest.main()
