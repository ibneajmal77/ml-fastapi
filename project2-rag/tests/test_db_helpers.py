from app.db import PostgresClient


def test_vector_literal_format():
    values = [0.1234567, -0.5, 1.0]

    literal = PostgresClient._vector_literal(values)

    assert literal == "[0.123457,-0.500000,1.000000]"
