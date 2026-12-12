import unittest
from unittest.mock import patch
from apps.accounts.otp_crypto import generate_code, valid_code_format, digest_code, matches_code, bucket_digest

class CryptoTests(unittest.TestCase):
    def test_generated_codes_have_six_ascii_digits(self):
        self.assertTrue(all(valid_code_format(generate_code()) for _ in range(300)))
    def test_leading_zero(self):
        with patch("apps.accounts.otp_crypto.secrets.randbelow", return_value=42):
            self.assertEqual(generate_code(), "000042")
    def test_bad_formats(self):
        for value in (None, 123456, "12345", "1234567", "１２３４５６", "12345\n", "abcdef"):
            self.assertFalse(valid_code_format(value))
    def test_digest_binding(self):
        digest = digest_code("pepper", "id", "+12025550123", "000123")
        self.assertEqual(len(digest), 64)
        self.assertTrue(matches_code("pepper", "id", "+12025550123", "000123", digest))
        for args in [("other","id","+12025550123","000123"),("pepper","id2","+12025550123","000123"),("pepper","id","+12025550124","000123"),("pepper","id","+12025550123","000124")]:
            self.assertFalse(matches_code(*args, digest))
    def test_bucket_domain_separation(self):
        self.assertNotEqual(bucket_digest("key","send-phone","abc"),bucket_digest("key","verify-phone","abc"))
        self.assertNotEqual(bucket_digest("key","send-phone","abc"),bucket_digest("other","send-phone","abc"))
