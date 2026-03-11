from databricks.sdk.runtime import spark
import logging

logger = logging.getLogger("PassengerAdvocateAgent")

TABLE = "hive_metastore.default.ontime_cleaned"


def get_flight_status(flight_number: str, flight_date: str):
    """
    Queries DOT on-time data for a specific flight.
    Returns a safe 'not found' response on any failure.
    """
    try:
        if not flight_number or not flight_date:
            return {"found": False}

        airline = "".join(c for c in flight_number if c.isalpha())
        digits = "".join(c for c in flight_number if c.isdigit())

        if not airline or not digits:
            return {"found": False}

        q = f"""
        SELECT *
        FROM {TABLE}
        WHERE IATA_CODE_Reporting_Airline = '{airline}'
          AND Flight_Number_Reporting_Airline = {int(digits)}
          AND to_date(FlightDate) = to_date('{flight_date}')
        LIMIT 1
        """

        rows = spark.sql(q).collect()
        if not rows:
            return {"found": False}

        r = rows[0].asDict()
        return {
            "found": True,
            "flight_number": flight_number,
            "flight_date": flight_date,
            "status": "Cancelled" if r.get("Cancelled") == 1 else "On Time",
            "airline_code": r.get("IATA_CODE_Reporting_Airline"),
        }

    except Exception as e:
        logger.error(f"SQL execution failed: {e}")
        return {"found": False}
