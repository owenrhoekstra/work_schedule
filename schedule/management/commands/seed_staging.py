"""Seed the staging database with sample multi-tenant data.

Only runs when settings.STAGING is true. Idempotent: every creation uses
get_or_create, so re-running doesn't duplicate.

Companies
- Staging Vet Clinic (A): allow_member_view_all=True, two teams
  (Front Desk: view-all on, Clinical: view-all off)
- Staging Dental (B): allow_member_view_all=False, one team (Main)

Users (all share PASSWORD below; username == email except the superuser)
- super / staging              platform admin (is_staff + is_superuser), no memberships
- admin@staging.example.com   company admin at A, no Employee row
- manager@staging.example.com Morgan, member at A, team admin on both teams
- reception@staging.example.com Riley, member at A, Front Desk
- tech@staging.example.com    Taylor, Employee at BOTH A and B (multi-tenant)
- admin-b@staging.example.com company admin at B only

Schedule states covered (company A)
- 1-week pattern, 2-week rotation + one-off shift override, standard pattern,
  employee leaving in 14 days, former employee, new hire with no schedule,
  company-wide holiday + team-scoped closure next week.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# NOTE: adjust this import to wherever your grant helpers actually live.
from schedule.admin_grants import (
    grant_company_admin_perms,
    grant_member_baseline_perms,
    grant_team_admin_perms,
)
from schedule.models import (
    Company,
    CompanyMembership,
    DayOverride,
    Employee,
    EmployeeTeam,
    EmploymentPeriod,
    Shift,
    ShiftOverride,
    ShiftPattern,
    Team,
    TeamMembership,
    TeamRole,
    Title,
)

PASSWORD = "staging"


class Command(BaseCommand):
    help = "Seed staging database with sample companies, teams, and employees."

    def handle(self, *args, **options):
        if not settings.STAGING:
            raise CommandError(
                "Refusing to run: DJANGO_STAGING is not true. This "
                "command is for the staging environment only."
            )

        self.today = timezone.localdate()
        self.monday = self.today - timedelta(days=self.today.weekday())
        self.epoch = self.monday - timedelta(weeks=52)

        with transaction.atomic():
            vet, dental = self._seed_companies()
            teams = self._seed_teams(vet, dental)
            roles = self._seed_roles(teams)
            titles = self._seed_titles(vet, dental)
            users = self._seed_users()
            self._seed_memberships(vet, dental, teams, users)
            self._seed_vet_employees(vet, teams, roles, titles, users)
            self._seed_dental_employees(dental, teams, users)
            self._seed_day_overrides(vet, teams)

        self.stdout.write(self.style.SUCCESS("Staging data seeded."))
        self.stdout.write(f"  Log in as any seeded user; password is '{PASSWORD}'.")

    # ------------------------------------------------------------------
    # Tenants
    # ------------------------------------------------------------------

    def _seed_companies(self):
        vet, _ = Company.objects.get_or_create(
            slug="staging-vet",
            defaults={
                "name": "Staging Vet Clinic",
                "cycle_epoch": self.epoch,
                "site_url": "http://localhost:8000",
                "app_name": "Vet Schedule",
                "allow_member_view_all": True,
            },
        )
        dental, _ = Company.objects.get_or_create(
            slug="staging-dental",
            defaults={
                "name": "Staging Dental",
                "cycle_epoch": self.epoch,
                "site_url": "http://localhost:8000",
                "app_name": "Dental Schedule",
                "allow_member_view_all": False,
            },
        )
        self.stdout.write("  companies ready")
        return vet, dental

    def _seed_teams(self, vet, dental):
        def team(company, name, view_all):
            obj, _ = Team.objects.get_or_create(
                company=company,
                name=name,
                defaults={"allow_member_view_all": view_all},
            )
            return obj

        teams = {
            "front": team(vet, "Front Desk", True),
            "clinical": team(vet, "Clinical", False),
            "main": team(dental, "Main", False),
        }
        self.stdout.write("  teams ready")
        return teams

    def _seed_roles(self, teams):
        def role(team, name, order):
            obj, _ = TeamRole.objects.get_or_create(
                team=team, name=name, defaults={"display_order": order}
            )
            return obj

        roles = {
            "manager": role(teams["front"], "Manager", 0),
            "receptionist": role(teams["front"], "Receptionist", 10),
            "vet": role(teams["clinical"], "Veterinarian", 0),
            "tech": role(teams["clinical"], "Technician", 10),
            "hygienist": role(teams["main"], "Hygienist", 0),
        }
        self.stdout.write("  team roles ready")
        return roles

    def _seed_titles(self, vet, dental):
        titles = {}
        for key, company in (("vet", vet), ("dental", dental)):
            titles[key], _ = Title.objects.get_or_create(
                company=company,
                team=None,
                name="Dr.",
                defaults={"display_order": 10},
            )
        self.stdout.write("  titles ready")
        return titles

    # ------------------------------------------------------------------
    # Users + access
    # ------------------------------------------------------------------

    def _user(self, email, first, last):
        user, created = User.objects.get_or_create(
            username = email.split("@")[0],
            defaults={"email": email, "first_name": first, "last_name": last},
        )
        if created:
            user.set_password(PASSWORD)
            user.save()
        return user

    def _seed_superuser(self):
        # Platform admin: no memberships on purpose. Access to every company
        # comes from is_superuser, not from CompanyMembership rows.
        user, created = User.objects.get_or_create(
            username="super",
            defaults={"email": "super@staging.example.com"},
        )
        if created or not (user.is_staff and user.is_superuser):
            user.is_staff = True
            user.is_superuser = True
            if created:
                user.set_password(PASSWORD)
            user.save()
        return user

    def _seed_users(self):
        users = {
            "super": self._seed_superuser(),
            "admin": self._user("admin@staging.example.com", "Ada", "Admin"),
            "manager": self._user("manager@staging.example.com", "Morgan", "Manager"),
            "reception": self._user(
                "reception@staging.example.com", "Riley", "Reception"
            ),
            "tech": self._user("tech@staging.example.com", "Taylor", "Tech"),
            "admin_b": self._user("admin-b@staging.example.com", "Bea", "AdminB"),
        }
        self.stdout.write("  users ready")
        return users

    def _seed_memberships(self, vet, dental, teams, users):
        def company_m(user, company, role):
            CompanyMembership.objects.get_or_create(
                user=user,
                company=company,
                defaults={"role": role, "status": CompanyMembership.STATUS_ACTIVE},
            )

        def team_m(user, team, role):
            TeamMembership.objects.get_or_create(
                user=user,
                team=team,
                valid_to=None,
                defaults={"role": role, "valid_from": self.epoch},
            )

        company_m(users["admin"], vet, CompanyMembership.ROLE_ADMIN)
        company_m(users["manager"], vet, CompanyMembership.ROLE_MEMBER)
        company_m(users["reception"], vet, CompanyMembership.ROLE_MEMBER)
        company_m(users["tech"], vet, CompanyMembership.ROLE_MEMBER)
        company_m(users["tech"], dental, CompanyMembership.ROLE_MEMBER)
        company_m(users["admin_b"], dental, CompanyMembership.ROLE_ADMIN)

        team_m(users["manager"], teams["front"], TeamMembership.ROLE_ADMIN)
        team_m(users["manager"], teams["clinical"], TeamMembership.ROLE_ADMIN)
        team_m(users["reception"], teams["front"], TeamMembership.ROLE_MEMBER)
        team_m(users["tech"], teams["clinical"], TeamMembership.ROLE_MEMBER)
        team_m(users["tech"], teams["main"], TeamMembership.ROLE_MEMBER)
        self.stdout.write("  memberships ready")

        # Mirror what the real promote/join paths do. Seeding rows directly
        # bypasses them, so grants have to be applied by hand. All helpers
        # are idempotent. (`super` is a superuser and needs none of this.)
        for key in ("manager", "reception", "tech"):
            grant_member_baseline_perms(users[key])  # view_shift, view_employee
        grant_team_admin_perms(users["manager"])
        grant_company_admin_perms(users["admin"])
        grant_company_admin_perms(users["admin_b"])
        self.stdout.write("  permissions granted")

    # ------------------------------------------------------------------
    # Employees
    # ------------------------------------------------------------------

    def _employee(
        self,
        company,
        email,
        first,
        last,
        start_date,
        user=None,
        title=None,
        last_day=None,
        is_active=True,
    ):
        emp, created = Employee.objects.get_or_create(
            company=company,
            email=email,
            defaults={
                "first_name": first,
                "last_name": last,
                "start_date": start_date,
                "last_day": last_day,
                "is_active": is_active,
                "user": user,
                "title": title,
            },
        )
        if created:
            EmploymentPeriod.objects.create(
                employee=emp,
                start_date=start_date,
                end_date=last_day + timedelta(days=1) if last_day else None,
            )
        return emp, created

    def _link(self, employee, team, role=None, is_default=True, valid_to=None):
        EmployeeTeam.objects.get_or_create(
            employee=employee,
            team=team,
            valid_from=employee.start_date,
            defaults={"role": role, "is_default": is_default, "valid_to": valid_to},
        )

    def _seed_vet_employees(self, vet, teams, roles, titles, users):
        m = self.monday
        front, clinical = teams["front"], teams["clinical"]

        # 1. Manager: 1-week pattern, on BOTH teams (default = Front Desk)
        mgr, created = self._employee(
            vet,
            "manager@staging.example.com",
            "Morgan",
            "Manager",
            m - timedelta(weeks=52),
            user=users["manager"],
        )
        self._link(mgr, front, roles["manager"], is_default=True)
        self._link(mgr, clinical, None, is_default=False)
        if created:
            self._seed_pattern(
                mgr, mgr.start_date, 1, {d: ("09:00", "17:00") for d in range(5)}
            )

        # 2. Reception: 2-week rotation + one-off override
        recep, created = self._employee(
            vet,
            "reception@staging.example.com",
            "Riley",
            "Reception",
            m - timedelta(weeks=26),
            user=users["reception"],
        )
        self._link(recep, front, roles["receptionist"])
        if created:
            self._seed_pattern(
                recep,
                recep.start_date,
                2,
                {
                    **{(0, d): ("08:00", "16:00") for d in range(5)},
                    **{(1, d): ("12:00", "20:00") for d in range(5)},
                },
            )
            ShiftOverride.objects.get_or_create(
                employee=recep,
                date=m + timedelta(days=2),
                defaults={"start_time": "10:00", "end_time": "18:00"},
            )

        # 3. Technician: standard pattern, also employed at Staging Dental
        tech, created = self._employee(
            vet,
            "tech@staging.example.com",
            "Taylor",
            "Tech",
            m - timedelta(weeks=8),
            user=users["tech"],
        )
        self._link(tech, clinical, roles["tech"])
        if created:
            self._seed_pattern(
                tech, tech.start_date, 1, {d: ("10:00", "18:00") for d in range(4)}
            )

        # 4. Vet leaving in 14 days (has a title, so name rendering gets tested)
        leaving, created = self._employee(
            vet,
            "leaving@staging.example.com",
            "Sam",
            "Leaving",
            m - timedelta(weeks=12),
            title=titles["vet"],
            last_day=self.today + timedelta(days=14),
        )
        self._link(leaving, clinical, roles["vet"])
        if created:
            self._seed_pattern(
                leaving,
                leaving.start_date,
                1,
                {0: ("08:00", "14:00"), 2: ("08:00", "14:00"), 4: ("08:00", "14:00")},
            )

        # 5. Former employee (departed 4 weeks ago), link closed out
        former, _ = self._employee(
            vet,
            "former@staging.example.com",
            "Frances",
            "Former",
            m - timedelta(weeks=104),
            last_day=m - timedelta(weeks=4),
            is_active=False,
        )
        self._link(
            former,
            front,
            roles["receptionist"],
            is_default=False,
            valid_to=former.last_day + timedelta(days=1),
        )

        # 6. New hire: on a team, but no schedule (empty state)
        newhire, _ = self._employee(
            vet, "newhire@staging.example.com", "Nora", "Newhire", m
        )
        self._link(newhire, front, roles["receptionist"])

        self.stdout.write("  vet clinic employees ready")

    def _seed_dental_employees(self, dental, teams, users):
        m = self.monday

        # Same person as Taylor at the vet clinic: one Employee row per company
        tech_b, created = self._employee(
            dental,
            "tech@staging.example.com",
            "Taylor",
            "Tech",
            m - timedelta(weeks=4),
            user=users["tech"],
        )
        self._link(tech_b, teams["main"])
        if created:
            self._seed_pattern(
                tech_b,
                tech_b.start_date,
                1,
                {4: ("09:00", "15:00"), 5: ("09:00", "13:00")},
            )

        # Second company needs at least one person nobody at A should ever see
        evan, created = self._employee(
            dental,
            "evan@staging.example.com",
            "Evan",
            "Dental",
            m - timedelta(weeks=20),
        )
        self._link(evan, teams["main"])
        if created:
            self._seed_pattern(
                evan, evan.start_date, 1, {d: ("08:30", "16:30") for d in range(5)}
            )

        self.stdout.write("  dental employees ready")

    # ------------------------------------------------------------------
    # Day overrides
    # ------------------------------------------------------------------

    def _seed_day_overrides(self, vet, teams):
        # Company-wide holiday
        DayOverride.objects.get_or_create(
            company=vet,
            team=None,
            date=self.monday + timedelta(weeks=1, days=3),
            defaults={"status": DayOverride.STATUS_HOLIDAY},
        )
        # Team-scoped closure (Clinical only)
        DayOverride.objects.get_or_create(
            company=vet,
            team=teams["clinical"],
            date=self.monday + timedelta(weeks=2, days=1),
            defaults={"status": DayOverride.STATUS_CLOSED},
        )
        self.stdout.write("  day overrides ready")

    # ------------------------------------------------------------------
    # Pattern helper
    # ------------------------------------------------------------------

    def _seed_pattern(self, employee, effective_from, cycle_weeks, shifts):
        # ShiftPattern.save() fills company from employee.
        pattern, created = ShiftPattern.objects.get_or_create(
            employee=employee,
            effective_from=effective_from,
            defaults={"cycle_weeks": cycle_weeks, "effective_to": None},
        )
        if not created:
            return
        for key, (start, end) in shifts.items():
            week_offset, day = key if isinstance(key, tuple) else (0, key)
            Shift.objects.create(
                pattern=pattern,
                week_offset=week_offset,
                day=day,
                start_time=start,
                end_time=end,
            )
