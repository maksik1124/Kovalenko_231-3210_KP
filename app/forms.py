from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, IntegerField, TextAreaField, DateTimeLocalField, FileField
from wtforms.validators import DataRequired, Email, Length, EqualTo

class RegisterForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Пароль", validators=[DataRequired(), Length(min=6)])
    confirm = PasswordField("Подтверждение пароля", validators=[DataRequired(), EqualTo("password")])
    submit = SubmitField("Зарегистрироваться")

class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Пароль", validators=[DataRequired()])
    submit = SubmitField("Войти")

class FilmForm(FlaskForm):
    title = StringField("Название", validators=[DataRequired(), Length(max=200)])
    description = TextAreaField("Описание")
    duration_min = IntegerField("Длительность (мин.)", validators=[DataRequired()])
    age_rating = StringField("Возрастной рейтинг", validators=[Length(max=8)])
    genre = StringField("Жанр", validators=[Length(max=100)])
    poster = FileField("Постер")
    submit = SubmitField("Сохранить")
