from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from math import ceil
from typing import Any, Dict, List, Tuple


class AnalyticsService:
    """Service for calculating nutrition analytics and progress metrics."""

    # ================= CONSTANTS =================
    CALORIES_PER_KG_FAT = 7700

    # ================= DATE HELPERS =================
    @staticmethod
    def get_last_7_days_range() -> Tuple[str, str]:
        """Returns (start_date, end_date) as YYYY-MM-DD strings."""
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=6)
        return str(start_date), str(end_date)

    @staticmethod
    def get_day_of_week(date_str: str) -> str:
        """Convert YYYY-MM-DD → Mon/Tue/Wed..."""
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            return date_obj.strftime("%a")
        except (ValueError, TypeError):
            return "???"

    @staticmethod
    def normalize_goal_type(goal_type: object | None) -> str:
        """
        Normalize goal type to standard format.
        Handles various input formats and returns lowercase with underscores.
        """
        if not goal_type:
            return "keep_fit"

        normalized = str(goal_type).strip().lower().replace(" ", "_")

        # Map common variations
        goal_map = {
            "gain_muscles": "gain_muscle",
            "gain_muscle": "gain_muscle",
            "lose_weight": "lose_weight",
            "gain_weight": "gain_weight",
            "keep_fit": "keep_fit",
            "maintain": "keep_fit",
            "maintain_weight": "keep_fit",
        }

        return goal_map.get(normalized, "keep_fit")

    @staticmethod
    def calculate_maintenance_calories(
        weight: object,
        height: object,
        age: object,
        gender: object,
        activity_level: object
    ) -> int:
        """
        Estimate daily maintenance calories using the user's
        weight, height, age, gender, and activity level.

        Expected units:
        - Weight: kilograms
        - Height: centimeters
        - Age: years
        """

        try:
            weight_value = float(weight)
            height_value = float(height)
            age_value = int(float(age))
        except (TypeError, ValueError):
            return 0

        if (
            weight_value <= 0
            or height_value <= 0
            or age_value <= 0
        ):
            return 0

        gender_value = str(gender or "").strip().lower()

        activity_value = (
            str(activity_level or "")
            .strip()
            .lower()
            .replace("_", " ")
            .replace("-", " ")
        )

        # Remove repeated spaces
        activity_value = " ".join(activity_value.split())

        if gender_value in ("male", "m"):
            bmr = (
                (10 * weight_value)
                + (6.25 * height_value)
                - (5 * age_value)
                + 5
            )

        elif gender_value in ("female", "f"):
            bmr = (
                (10 * weight_value)
                + (6.25 * height_value)
                - (5 * age_value)
                - 161
            )

        else:
            # Gender value was missing or unsupported.
            return 0

        activity_factors = {
            "sedentary": 1.2,
            "not very active": 1.2,
            "lightly active": 1.375,
            "light active": 1.375,
            "moderately active": 1.55,
            "moderate": 1.55,
            "active": 1.55,
            "very active": 1.725,
            "extra active": 1.9
        }

        activity_factor = activity_factors.get(
            activity_value
        )

        if activity_factor is None:
            return 0

        maintenance_calories = bmr * activity_factor

        return max(round(maintenance_calories), 0)

    # ================= DATA GROUPING =================

    @staticmethod
    def group_entries_by_day(
        food_entries: Iterable[object]
    ) -> Dict[str, float]:
        """
        Group food records by date and calculate the
        positive calorie total for each recorded day.

        Supports dictionary rows containing either:
        - Created_at / Calories
        - created_at / calories
        """

        daily: Dict[str, float] = {}

        for entry in food_entries:
            if not isinstance(entry, Mapping):
                continue

            # --------------------------------------
            # Read the date
            # --------------------------------------

            created_at = entry.get(
                "Created_at"
            )

            if created_at is None:
                created_at = entry.get(
                    "created_at"
                )

            if isinstance(created_at, datetime):
                date_str = (
                    created_at.date().isoformat()
                )

            elif isinstance(created_at, date):
                date_str = created_at.isoformat()

            elif isinstance(created_at, str):
                date_parts = (
                    created_at.strip().split()
                )

                if not date_parts:
                    continue

                try:
                    date_str = date.fromisoformat(
                        date_parts[0]
                    ).isoformat()

                except ValueError:
                    continue

            else:
                continue

            # --------------------------------------
            # Read the calorie amount
            # --------------------------------------

            raw_calories = entry.get(
                "Calories"
            )

            if raw_calories is None:
                raw_calories = entry.get(
                    "calories",
                    0
                )

            if isinstance(
                raw_calories,
                (int, float, Decimal)
            ):
                calories = float(
                    raw_calories
                )

            elif isinstance(raw_calories, str):
                try:
                    calories = float(
                        raw_calories.strip()
                    )

                except ValueError:
                    continue

            else:
                continue

            # Zero or negative values do not represent
            # a valid logged calorie-intake day.
            if calories <= 0:
                continue

            daily[date_str] = (
                daily.get(date_str, 0.0)
                + calories
            )

        return daily

    # ================= WEEKLY METRICS =================

    @staticmethod
    def calculate_weekly_metrics(
        daily_calories: Dict[str, float],
        daily_goal: int,
        maintenance_calories: int,
        goal_type: object | None
    ) -> Dict[str, Any]:
        """
        Calculate weekly calorie-target adherence and a rough
        seven-day weight-change projection.

        DailyNetGoal is used for target adherence.

        Maintenance calories are used for the rough gain/loss
        projection.
        """

        goal_type = AnalyticsService.normalize_goal_type(
            goal_type
        )

        try:
            daily_goal = max(
                int(float(daily_goal)),
                0
            )
        except (TypeError, ValueError):
            daily_goal = 0

        try:
            maintenance_calories = max(
                int(float(maintenance_calories)),
                0
            )
        except (TypeError, ValueError):
            maintenance_calories = 0

        # Keep only valid dates with a positive calorie total.
        valid_daily_calories: Dict[str, float] = {}

        for date_key, raw_calories in daily_calories.items():
            try:
                normalized_date = date.fromisoformat(
                    str(date_key).strip().split()[0]
                )

                calories = float(raw_calories)

            except (TypeError, ValueError, IndexError):
                continue

            if calories <= 0:
                continue

            valid_daily_calories[
                normalized_date.isoformat()
            ] = calories

        # Use the cleaned dictionary for every following calculation.
        daily_calories = valid_daily_calories

        total = sum(daily_calories.values())
        logged_days = len(daily_calories)
        total_days = 7

        avg = (
            total / logged_days
            if logged_days > 0
            else 0
        )

        # ---------------- Target adherence ----------------

        adherence_days = (
            AnalyticsService._count_adherence_days(
                daily_calories,
                daily_goal,
                threshold=0.05
            )
        )

        adherence_percentage = (
            adherence_days / logged_days * 100
            if logged_days > 0
            else 0
        )

        target_for_logged_days = (
            daily_goal * logged_days
        )

        target_difference = (
            total - target_for_logged_days
        )

        if target_difference > 0:
            target_status = "above"

        elif target_difference < 0:
            target_status = "below"

        else:
            target_status = "on_target"

        # ---------------- Weekly projection ----------------
        #
        # The projection uses the average intake from logged
        # days and assumes that average continues for 7 days.

        projection_available = (
            logged_days > 0
            and maintenance_calories > 0
        )

        if projection_available:
            projected_weekly_intake = avg * total_days

            projected_weekly_maintenance = (
                maintenance_calories * total_days
            )

            projected_weekly_energy_balance = (
                projected_weekly_intake
                - projected_weekly_maintenance
            )

            estimated_weight_change = round(
                projected_weekly_energy_balance
                / AnalyticsService.CALORIES_PER_KG_FAT,
                2
            )

        else:
            projected_weekly_intake = 0
            projected_weekly_maintenance = 0
            projected_weekly_energy_balance = 0
            estimated_weight_change = 0.0

        result: Dict[str, Any] = {
            "goal_type": goal_type,

            "avg_daily_intake": round(avg),
            "total_weekly_intake": int(round(total)),

            "total_days": total_days,
            "logged_days": logged_days,

            "daily_goal": daily_goal,
            "maintenance_calories": maintenance_calories,

            "target_for_logged_days": int(
                round(target_for_logged_days)
            ),

            "target_difference": int(
                round(target_difference)
            ),

            "target_status": target_status,

            "adherence_percentage": round(
                adherence_percentage,
                1
            ),

            "days_on_track": adherence_days,

            "adherence_description": (
                "Logged days within ±5% of goal"
            ),

            "projection_available": projection_available,

            "projected_weekly_intake": int(
                round(projected_weekly_intake)
            ),

            "projected_weekly_maintenance": int(
                round(projected_weekly_maintenance)
            ),

            "projected_weekly_energy_balance": int(
                round(projected_weekly_energy_balance)
            ),

            "estimated_change": (
                estimated_weight_change
            ),

            "estimated_change_unit": (
                "kg rough weekly projection"
            )
        }

        return result

    # ================= ADHERENCE CALCULATION =================

    @staticmethod
    def _count_adherence_days(
        daily_calories: Dict[str, float],
        daily_goal: int,
        threshold: float = 0.05
    ) -> int:
        """
        Count days where calorie intake is within ±(threshold * goal).
        Default: ±5% of daily goal.
        """
        if daily_goal <= 0:
            return 0

        count = 0
        low = daily_goal * (1 - threshold)
        high = daily_goal * (1 + threshold)

        for cal in daily_calories.values():
            try:
                if low <= float(cal) <= high:
                    count += 1
            except (ValueError, TypeError):
                continue

        return count

    # ================= CHART DATA =================
    @staticmethod
    def prepare_chart_data(
        daily_calories: Dict[str, float],
        start_date: object = None
    ) -> Tuple[List[str], List[float]]:
        """
        Prepare Monday-to-Sunday data for the selected week.
        """

        if isinstance(start_date, datetime):
            week_start = start_date.date()

        elif isinstance(start_date, date):
            week_start = start_date

        elif isinstance(start_date, str):
            try:
                week_start = datetime.strptime(
                    start_date,
                    "%Y-%m-%d"
                ).date()
            except ValueError:
                week_start = None

        else:
            week_start = None

        if week_start is None:
            today = datetime.now().date()

            week_start = today - timedelta(
                days=today.weekday()
            )

        dates = [
            week_start + timedelta(days=index)
            for index in range(7)
        ]

        labels: List[str] = []
        values: List[float] = []

        for selected_date in dates:
            date_key = selected_date.isoformat()

            labels.append(
                selected_date.strftime(
                    "%a\n%d"
                )
            )

            try:
                values.append(
                    max(
                        float(
                            daily_calories.get(
                                date_key,
                                0
                            )
                        ),
                        0
                    )
                )
            except (TypeError, ValueError):
                values.append(0)

        return labels, values

    @staticmethod
    def get_chart_max_height(
        values: List[float],
        buffer: float = 0.2
    ) -> float:
        """
        Return a safe maximum chart value rounded upward
        to the nearest 500 calories.
        """
        numeric_values = []

        for value in values:
            try:
                numeric_values.append(max(float(value), 0.0))
            except (TypeError, ValueError):
                continue

        if not numeric_values or max(numeric_values) <= 0:
            return 2500

        max_with_buffer = max(numeric_values) * (1 + buffer)

        return max(
            500,
            ceil(max_with_buffer / 500) * 500
        )

    # ================= UI INTERPRETATION =================

    @staticmethod
    def get_goal_interpretation(
        metrics: Dict[str, Any],
        goal_type: object | None,
        daily_goal: int
    ) -> Dict[str, Any]:
        """
        Create an interpretation using target adherence and
        the sign of the rough weekly weight projection.
        """

        goal_type = AnalyticsService.normalize_goal_type(
            goal_type
        )

        logged_days = int(
            metrics.get("logged_days", 0) or 0
        )

        if logged_days == 0:
            return {
                "title": "No Records Yet",
                "message": (
                    "Log your food intake to view your "
                    "weekly progress."
                ),
                "emoji": "📋",
                "color": (0.5, 0.5, 0.5, 1)
            }

        adherence = float(
            metrics.get(
                "adherence_percentage",
                0
            ) or 0
        )

        days_on_track = int(
            metrics.get("days_on_track", 0) or 0
        )

        projection_available = bool(
            metrics.get(
                "projection_available",
                False
            )
        )

        if not projection_available:
            return {
                "title": "Target Progress",
                "message": (
                    f"You were within your calorie target "
                    f"on {days_on_track} of "
                    f"{logged_days} logged days. "
                    f"A weight projection is unavailable "
                    f"because maintenance calories could "
                    f"not be calculated."
                ),
                "emoji": "📊",
                "color": (0.5, 0.5, 0.5, 1)
            }

        estimated_change = float(
            metrics.get(
                "estimated_change",
                0
            ) or 0
        )

        if estimated_change < -0.01:
            amount = abs(
                estimated_change
            )

            title = "Projected Weight Loss"

            message = (
                f"Based on your average recorded intake, "
                f"your rough weekly projection is about "
                f"{amount:.2f} kg loss. "
                f"Target adherence: {adherence:.0f}%."
            )

            color = (0, 0.7, 0, 1)

        elif estimated_change > 0.01:
            amount = estimated_change

            title = "Projected Weight Gain"

            message = (
                f"Based on your average recorded intake, "
                f"your rough weekly projection is about "
                f"{amount:.2f} kg gain. "
                f"Target adherence: {adherence:.0f}%."
            )

            if goal_type in (
                "gain_weight",
                "gain_muscle"
            ):
                color = (0, 0.7, 0, 1)

            else:
                color = (1, 0.6, 0, 1)

        else:
            title = "Near Maintenance"

            message = (
                f"Your average recorded intake is close "
                f"to estimated maintenance. "
                f"Target adherence: {adherence:.0f}%."
            )

            color = (0.2, 0.6, 0.8, 1)

        return {
            "title": title,
            "message": message,
            "emoji": "",
            "color": color
        }
