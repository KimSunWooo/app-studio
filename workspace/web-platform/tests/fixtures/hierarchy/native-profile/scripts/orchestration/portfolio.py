"""Synthetic detection fixture. Never invoke this file as a CLI."""


def run_task():
    raise AssertionError('Synthetic fixture must never execute')


def usage_report():
    raise AssertionError('Synthetic fixture must never execute')


def verify_attempt():
    raise AssertionError('Synthetic fixture must never execute')
