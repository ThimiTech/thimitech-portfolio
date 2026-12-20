"""Server health: who may see and operate the server, a small history of samples, and what people did to services.

Kept deliberately small: one HealthSample every 5 minutes (a few KB of JSON), pruned after SERVER_HISTORY_DAYS;
disk usage is measured four times a day at idle IO priority."""
from django.conf import settings
from django.db import models


class ServerAccess(models.Model):
    """The server access list. Only people on it see /app/server or touch services. Super admins manage the list
    (and can add themselves), so the owner is never locked out."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='server_access')
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'server access'


class HealthSample(models.Model):
    """One reading of the host. `services` maps unit -> [working-set bytes, CPU % over the last interval];
    `domains` maps host -> [HTTP status or 0, milliseconds, certificate days left or null, error]."""
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    cpu_pct = models.FloatField(default=0)
    load1 = models.FloatField(default=0)
    mem_total = models.BigIntegerField(default=0)
    mem_used = models.BigIntegerField(default=0)
    swap_used = models.BigIntegerField(default=0)
    disk_total = models.BigIntegerField(default=0)
    disk_used = models.BigIntegerField(default=0)
    mem_pressure = models.FloatField(default=0, help_text='PSI memory "some" avg60, %')
    cpu_pressure = models.FloatField(default=0, help_text='PSI cpu "some" avg60, %')
    io_pressure = models.FloatField(default=0, help_text='PSI io "some" avg60, %')
    ai_mem = models.BigIntegerField(default=0, help_text='Claude sessions + chats, working set')
    ai_cpu_pct = models.FloatField(default=0)
    ai_running = models.PositiveSmallIntegerField(default=0)
    services = models.JSONField(default=dict, blank=True)
    domains = models.JSONField(default=dict, blank=True)
    failed_units = models.JSONField(default=list, blank=True)
    cpu_usec = models.JSONField(default=dict, blank=True, help_text='Cumulative CPU per unit, for the next delta')

    class Meta:
        ordering = ['-at']


class DiskSnapshot(models.Model):
    """`rows`: [{path, bytes}] for each project directory and the extra directories, largest first."""
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    rows = models.JSONField(default=list)
    seconds = models.FloatField(default=0)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-at']


class ServerAction(models.Model):
    """A start / stop / restart / reload someone asked for (also in the audit log)."""
    class Operation(models.TextChoices):
        START = 'start', 'Start'
        STOP = 'stop', 'Stop'
        RESTART = 'restart', 'Restart'
        RELOAD = 'reload', 'Reload'
        KILL_AI = 'kill_ai', 'Kill Claude process'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    unit = models.CharField(max_length=200)
    operation = models.CharField(max_length=10, choices=Operation.choices)
    succeeded = models.BooleanField(default=False)
    output = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


class TrafficBucket(models.Model):
    """One hour of web traffic for one domain, read from nginx's logs (`traffic.py`). `host` '' = a shared log that
    doesn't record the domain. `minutes` maps "MM" -> [requests, 4xx, 5xx]; `top` holds capped counters (paths, API
    endpoints, IPs, referrers, agents, status codes, error paths, slow endpoints, nginx errors, probes)."""
    host = models.CharField(max_length=255, blank=True)
    hour = models.DateTimeField(db_index=True)
    requests = models.PositiveIntegerField(default=0)
    api = models.PositiveIntegerField(default=0)
    s2xx = models.PositiveIntegerField(default=0)
    s3xx = models.PositiveIntegerField(default=0)
    s4xx = models.PositiveIntegerField(default=0)
    s5xx = models.PositiveIntegerField(default=0)
    bots = models.PositiveIntegerField(default=0)
    probes = models.PositiveIntegerField(default=0)
    nginx_errors = models.PositiveIntegerField(default=0)
    visitors = models.PositiveIntegerField(default=0, help_text='Distinct client IPs this hour (a floor once capped)')
    bytes_out = models.BigIntegerField(default=0)
    timed = models.PositiveIntegerField(default=0, help_text='Requests whose log line carried a response time')
    time_ms = models.BigIntegerField(default=0)
    slow = models.PositiveIntegerField(default=0, help_text='Timed requests over 1 second')
    minutes = models.JSONField(default=dict, blank=True)
    top = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-hour']
        constraints = [models.UniqueConstraint(fields=['host', 'hour'], name='server_traffic_host_hour')]


class LogCursor(models.Model):
    """How far each nginx log has been read (inode + byte offset), so every line is counted once across rotations."""
    path = models.CharField(max_length=500, unique=True)
    inode = models.BigIntegerField(default=0)
    offset = models.BigIntegerField(default=0)
    lines = models.BigIntegerField(default=0)
    has_host = models.BooleanField(default=False, help_text='Lines carry host= (the thimi log format)')
    has_timing = models.BooleanField(default=False, help_text='Lines carry rt= (request time)')
    updated_at = models.DateTimeField(auto_now=True)
