"""Password reset integration tests using isolated local email delivery."""
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from app import store

class PasswordResetTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{
            "DATABASE_PATH":str(Path(self.tmp.name)/"test.db"),
            "PUBLIC_URL":"http://127.0.0.1:8000",
            "RESET_EMAIL_MODE":"local",
            "SMTP_HOST":"",
            "SMTP_FROM":"",
        })
        self.env.start()
        from app.main import rate
        rate.clear()
        # Only REST endpoints are under test; initialize the isolated database.
        # The MCP session manager intentionally supports one lifespan per process.
        store.init()
        self.client=TestClient(app)
        self.email="owner@example.com"
        self.old_password="Original123!"
        r=self.client.post("/api/auth/signup",json={"email":self.email,"password":self.old_password,"profile":{"city":"Pune","diet":"veg"}})
        self.assertEqual(r.status_code,200)
        self.session=r.json()["token"]
        self.uid=store.authenticate(self.session)
    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.tmp.cleanup()

    def request(self,email=None):
        return self.client.post("/api/auth/forgot-password",json={"email":email or self.email})
    def mails(self):
        return list((Path(self.tmp.name)/"reset_emails").glob("*.txt"))
    def link_token(self):
        text=self.mails()[0].read_text()
        return re.search(r"#reset=([A-Za-z0-9_-]+)",text)[1]
    def redeem(self,token,password="Changed123!"):
        return self.client.post("/api/auth/reset-password",json={"token":token,"new_password":password})

    def test_full_reset_and_session_revocation(self):
        self.assertEqual(self.request().status_code,202)
        self.assertEqual(len(self.mails()),1)
        token=self.link_token()
        with store.db() as c:
            row=c.execute("SELECT hash FROM password_resets WHERE user_id=?",(self.uid,)).fetchone()
            self.assertNotEqual(row["hash"],token)
            self.assertEqual(row["hash"],store.hash_token(token))
        self.assertEqual(self.redeem(token).status_code,200)
        self.assertIsNone(store.authenticate(self.session))
        self.assertEqual(self.client.post("/api/auth/login",json={"email":self.email,"password":self.old_password}).status_code,401)
        self.assertEqual(self.client.post("/api/auth/login",json={"email":self.email,"password":"Changed123!"}).status_code,200)
        self.assertEqual(self.redeem(token).status_code,400)

    def test_unknown_email_same_response_and_no_mail(self):
        unknown=self.request("unknown@example.com")
        self.assertEqual(len(self.mails()),0)
        known=self.request()
        self.assertEqual(unknown.status_code,known.status_code)
        self.assertEqual(unknown.json(),known.json())
        self.assertEqual(len(self.mails()),1)

    def test_expired_link(self):
        self.request()
        token=self.link_token()
        with store.db(True) as c:c.execute("UPDATE password_resets SET expires=?",(time.time()-1,))
        self.assertEqual(self.redeem(token).status_code,400)
        self.assertEqual(store.authenticate(self.session),self.uid)

    def test_cooldown_invalid_token_and_short_password(self):
        self.request();self.request()
        self.assertEqual(len(self.mails()),1)
        self.assertEqual(self.redeem("x"*40).status_code,400)
        self.assertEqual(self.redeem(self.link_token(),"short").status_code,422)

    def test_reissue_revokes_previous_link(self):
        self.request()
        old=self.link_token()
        with store.db(True) as c:c.execute("UPDATE password_resets SET created=?",(time.time()-61,))
        self.request()
        self.assertEqual(len(self.mails()),2)
        self.assertEqual(self.redeem(old).status_code,400)

    def test_local_delivery_cannot_be_used_on_public_url(self):
        with patch.dict(os.environ,{"PUBLIC_URL":"https://twiggy.example.com"}):
            self.assertEqual(self.request().status_code,503)
        self.assertEqual(len(self.mails()),0)

    def test_rate_limit_and_unconfigured_smtp(self):
        with patch.dict(os.environ,{"RESET_EMAIL_MODE":"smtp"}):
            self.assertEqual(self.request().status_code,503)
        for _ in range(4):self.request("someone@example.com")
        self.assertEqual(self.request().status_code,429)

if __name__=="__main__":unittest.main()
