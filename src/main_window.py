import sys
from typing import List, Optional
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget,
    QTableWidget, QTableWidgetItem, QPushButton, QLabel, QComboBox,
    QHeaderView, QDialog, QFormLayout, QLineEdit, QTextEdit, QMessageBox,
    QSplitter, QGroupBox, QMenuBar, QMenu, QStatusBar, QToolBar,
    QTabWidget, QDialogButtonBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from qfluentwidgets import (
    FluentWindow, NavigationItemPosition, FluentIcon as FIF,
    TableWidget, PushButton, ComboBox, LineEdit, TextEdit,
    InfoBar, InfoBarPosition, MessageBox as FluentMessageBox,
    CardWidget, StrongBodyLabel, CaptionLabel, SubtitleLabel, TitleLabel,
    ToolButton, StateToolTip, isDarkTheme, setTheme, Theme
)

from .ssh_client import SSHClient
from .crontab_parser import CrontabParser, CrontabTask
from .log_analyzer import LogAnalyzer
from .crontab_manager import CrontabManager


class LoadTasksThread(QThread):
    tasks_loaded = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def __init__(self, ssh_client: SSHClient):
        super().__init__()
        self.ssh_client = ssh_client

    def run(self):
        try:
            parser = CrontabParser(self.ssh_client)
            log_analyzer = LogAnalyzer(self.ssh_client)
            
            tasks = parser.get_all_crontabs()
            tasks = log_analyzer.analyze_cron_logs(tasks)
            
            self.tasks_loaded.emit(tasks)
        except Exception as e:
            self.error_occurred.emit(str(e))


class EditTaskDialog(QDialog):
    def __init__(self, task: Optional[CrontabTask] = None, parent=None):
        super().__init__(parent)
        self.task = task
        self.setWindowTitle("编辑定时任务" if task else "添加定时任务")
        self.setMinimumWidth(600)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        
        form_layout = QFormLayout()
        
        self.user_edit = LineEdit()
        self.user_edit.setText(self.task.user if self.task else "root")
        form_layout.addRow("用户:", self.user_edit)
        
        self.schedule_edit = LineEdit()
        self.schedule_edit.setText(self.task.schedule if self.task else "* * * * *")
        self.schedule_edit.setPlaceholderText("例如: * * * * * 或 @hourly")
        form_layout.addRow("调度表达式:", self.schedule_edit)
        
        self.command_edit = TextEdit()
        self.command_edit.setText(self.task.command if self.task else "")
        self.command_edit.setPlaceholderText("要执行的命令...")
        self.command_edit.setMaximumHeight(100)
        form_layout.addRow("命令:", self.command_edit)
        
        layout.addLayout(form_layout)
        
        examples = CaptionLabel(
            "常用调度表达式示例:\n"
            "* * * * * - 每分钟\n"
            "*/5 * * * * - 每5分钟\n"
            "0 * * * * - 每小时\n"
            "0 0 * * * - 每天\n"
            "0 0 * * 0 - 每周\n"
            "@hourly - 每小时\n"
            "@daily - 每天"
        )
        layout.addWidget(examples)
        
        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def get_user(self) -> str:
        return self.user_edit.text().strip()

    def get_schedule(self) -> str:
        return self.schedule_edit.text().strip()

    def get_command(self) -> str:
        return self.command_edit.toPlainText().strip()


class MainWindow(FluentWindow):
    def __init__(self, ssh_client: SSHClient):
        super().__init__()
        self.ssh_client = ssh_client
        self.tasks: List[CrontabTask] = []
        self.filtered_tasks: List[CrontabTask] = []
        self.crontab_manager = CrontabManager(ssh_client)
        
        self.setWindowTitle("Crontab GUI 控制器")
        self.setMinimumSize(1200, 800)
        
        self._init_navigation()
        self._init_home_page()
        self._init_logs_page()
        
        self.status_bar = self.statusBar()
        self.status_bar.showMessage(f"已连接到: {self.ssh_client.host}")
        
        self._load_tasks()

    def _init_navigation(self):
        self.home_widget = QWidget()
        self.home_widget.setObjectName("homePage")
        self.logs_widget = QWidget()
        self.logs_widget.setObjectName("logsPage")
        
        self.addSubInterface(self.home_widget, FIF.HOME, "任务管理")
        self.addSubInterface(self.logs_widget, FIF.DOCUMENT, "日志查看")

    def _init_home_page(self):
        layout = QVBoxLayout(self.home_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        title = TitleLabel("定时任务管理")
        layout.addWidget(title)
        
        filter_card = CardWidget()
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(20, 15, 20, 15)
        
        filter_layout.addWidget(StrongBodyLabel("用户过滤:"))
        self.user_filter = ComboBox()
        self.user_filter.addItem("全部用户")
        self.user_filter.setMinimumWidth(150)
        self.user_filter.currentTextChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.user_filter)
        
        filter_layout.addWidget(StrongBodyLabel("频率过滤:"))
        self.frequency_filter = ComboBox()
        self.frequency_filter.addItem("全部频率")
        self.frequency_filter.addItems([
            "每分钟", "每5分钟", "每10分钟", "每15分钟",
            "每30分钟", "每小时", "每天", "每周", "每月",
            "每年", "自定义", "未知"
        ])
        self.frequency_filter.setMinimumWidth(120)
        self.frequency_filter.currentTextChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.frequency_filter)
        
        filter_layout.addStretch()
        
        self.refresh_btn = PushButton("刷新")
        self.refresh_btn.setIcon(FIF.SYNC)
        self.refresh_btn.clicked.connect(self._load_tasks)
        filter_layout.addWidget(self.refresh_btn)
        
        self.add_btn = PushButton("添加任务")
        self.add_btn.setIcon(FIF.ADD)
        self.add_btn.clicked.connect(self._add_task)
        filter_layout.addWidget(self.add_btn)
        
        layout.addWidget(filter_card)
        
        self.table = TableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "用户", "频率", "调度表达式", "命令", "最后执行", "状态", "下次执行"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.horizontalHeader().resizeSection(3, 300)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.doubleClicked.connect(self._on_table_double_click)
        self.table.setMinimumHeight(400)
        
        layout.addWidget(self.table)
        
        action_card = CardWidget()
        action_layout = QHBoxLayout(action_card)
        action_layout.setContentsMargins(20, 15, 20, 15)
        
        self.edit_btn = PushButton("编辑选中任务")
        self.edit_btn.setIcon(FIF.EDIT)
        self.edit_btn.clicked.connect(self._edit_task)
        action_layout.addWidget(self.edit_btn)
        
        self.delete_btn = PushButton("删除选中任务")
        self.delete_btn.setIcon(FIF.DELETE)
        self.delete_btn.clicked.connect(self._delete_task)
        action_layout.addWidget(self.delete_btn)
        
        action_layout.addStretch()
        
        self.view_logs_btn = PushButton("查看任务日志")
        self.view_logs_btn.setIcon(FIF.DOCUMENT)
        self.view_logs_btn.clicked.connect(self._view_task_logs)
        action_layout.addWidget(self.view_logs_btn)
        
        layout.addWidget(action_card)
        
        hint = CaptionLabel(
            "提示: 双击表格中的任务可以快速编辑 | 状态颜色: 绿色=成功, 红色=失败, 灰色=未知"
        )
        layout.addWidget(hint)

    def _init_logs_page(self):
        layout = QVBoxLayout(self.logs_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        title = TitleLabel("系统日志查看")
        layout.addWidget(title)
        
        log_card = CardWidget()
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(20, 15, 20, 15)
        
        self.log_text = TextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 10))
        self.log_text.setMinimumHeight(500)
        log_layout.addWidget(self.log_text)
        
        btn_layout = QHBoxLayout()
        self.refresh_logs_btn = PushButton("刷新日志")
        self.refresh_logs_btn.setIcon(FIF.SYNC)
        self.refresh_logs_btn.clicked.connect(self._load_system_logs)
        btn_layout.addWidget(self.refresh_logs_btn)
        btn_layout.addStretch()
        log_layout.addLayout(btn_layout)
        
        layout.addWidget(log_card)
        
        self._load_system_logs()

    def _load_tasks(self):
        self.refresh_btn.setEnabled(False)
        self.status_bar.showMessage("正在加载任务...")
        
        self.load_thread = LoadTasksThread(self.ssh_client)
        self.load_thread.tasks_loaded.connect(self._on_tasks_loaded)
        self.load_thread.error_occurred.connect(self._on_load_error)
        self.load_thread.start()

    def _on_tasks_loaded(self, tasks: List[CrontabTask]):
        self.tasks = tasks
        self._update_user_filter()
        self._apply_filters()
        self.refresh_btn.setEnabled(True)
        self.status_bar.showMessage(f"已加载 {len(tasks)} 个任务")
        
        InfoBar.success(
            title="加载成功",
            content=f"成功加载 {len(tasks)} 个定时任务",
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP,
            duration=2000,
            parent=self
        )

    def _on_load_error(self, error: str):
        self.refresh_btn.setEnabled(True)
        self.status_bar.showMessage("加载失败")
        
        InfoBar.error(
            title="加载失败",
            content=error,
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP,
            duration=5000,
            parent=self
        )

    def _update_user_filter(self):
        current_selection = self.user_filter.currentText()
        users = set()
        for task in self.tasks:
            users.add(task.user)
        
        self.user_filter.blockSignals(True)
        self.user_filter.clear()
        self.user_filter.addItem("全部用户")
        self.user_filter.addItems(sorted(users))
        
        index = self.user_filter.findText(current_selection)
        if index >= 0:
            self.user_filter.setCurrentIndex(index)
        self.user_filter.blockSignals(False)

    def _apply_filters(self):
        user_filter = self.user_filter.currentText()
        frequency_filter = self.frequency_filter.currentText()
        
        self.filtered_tasks = []
        for task in self.tasks:
            if user_filter != "全部用户" and task.user != user_filter:
                continue
            if frequency_filter != "全部频率" and task.frequency != frequency_filter:
                continue
            self.filtered_tasks.append(task)
        
        self._update_table()

    def _update_table(self):
        self.table.setRowCount(len(self.filtered_tasks))
        
        for row, task in enumerate(self.filtered_tasks):
            user_item = QTableWidgetItem(task.user)
            self.table.setItem(row, 0, user_item)
            
            freq_item = QTableWidgetItem(task.frequency)
            self.table.setItem(row, 1, freq_item)
            
            schedule_item = QTableWidgetItem(task.schedule)
            self.table.setItem(row, 2, schedule_item)
            
            cmd_short = task.command[:60] + "..." if len(task.command) > 60 else task.command
            cmd_item = QTableWidgetItem(cmd_short)
            cmd_item.setToolTip(task.command)
            self.table.setItem(row, 3, cmd_item)
            
            last_run_str = task.last_run.strftime('%Y-%m-%d %H:%M:%S') if task.last_run else "未知"
            last_run_item = QTableWidgetItem(last_run_str)
            self.table.setItem(row, 4, last_run_item)
            
            status_item = QTableWidgetItem(task._get_status_display())
            if task.last_status == "success":
                status_item.setForeground(QColor("#00C853"))
            elif task.last_status == "failed":
                status_item.setForeground(QColor("#FF1744"))
            else:
                status_item.setForeground(QColor("#9E9E9E"))
            self.table.setItem(row, 5, status_item)
            
            next_run_str = task.next_run.strftime('%Y-%m-%d %H:%M:%S') if task.next_run else "未知"
            next_run_item = QTableWidgetItem(next_run_str)
            self.table.setItem(row, 6, next_run_item)

    def _on_table_double_click(self, index):
        self._edit_task()

    def _get_selected_task(self) -> Optional[CrontabTask]:
        selected_rows = self.table.selectedIndexes()
        if not selected_rows:
            InfoBar.warning(
                title="请选择任务",
                content="请先在表格中选择一个任务",
                orient=Qt.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=3000,
                parent=self
            )
            return None
        
        row = selected_rows[0].row()
        if row < len(self.filtered_tasks):
            return self.filtered_tasks[row]
        return None

    def _add_task(self):
        dialog = EditTaskDialog(parent=self)
        if dialog.exec_() == QDialog.Accepted:
            user = dialog.get_user()
            schedule = dialog.get_schedule()
            command = dialog.get_command()
            
            if not schedule or not command:
                InfoBar.error(
                    title="输入错误",
                    content="调度表达式和命令不能为空",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )
                return
            
            if not self.crontab_manager.validate_cron_expression(schedule):
                InfoBar.error(
                    title="调度表达式无效",
                    content="请检查调度表达式格式是否正确",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )
                return
            
            success = self.crontab_manager.add_task(user, schedule, command)
            
            if success:
                InfoBar.success(
                    title="添加成功",
                    content="定时任务已成功添加",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=2000,
                    parent=self
                )
                self._load_tasks()
            else:
                InfoBar.error(
                    title="添加失败",
                    content="无法添加定时任务，请检查用户权限",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )

    def _edit_task(self):
        task = self._get_selected_task()
        if not task:
            return
        
        dialog = EditTaskDialog(task, parent=self)
        if dialog.exec_() == QDialog.Accepted:
            new_schedule = dialog.get_schedule()
            new_command = dialog.get_command()
            new_user = dialog.get_user()
            
            if not new_schedule or not new_command:
                InfoBar.error(
                    title="输入错误",
                    content="调度表达式和命令不能为空",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )
                return
            
            if not self.crontab_manager.validate_cron_expression(new_schedule):
                InfoBar.error(
                    title="调度表达式无效",
                    content="请检查调度表达式格式是否正确",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )
                return
            
            if new_user != task.user:
                self.crontab_manager.delete_task(task)
                success = self.crontab_manager.add_task(new_user, new_schedule, new_command)
            else:
                success = self.crontab_manager.update_task(task, new_schedule, new_command)
            
            if success:
                InfoBar.success(
                    title="修改成功",
                    content="定时任务已成功修改",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=2000,
                    parent=self
                )
                self._load_tasks()
            else:
                InfoBar.error(
                    title="修改失败",
                    content="无法修改定时任务，请检查用户权限",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )

    def _delete_task(self):
        task = self._get_selected_task()
        if not task:
            return
        
        msg = FluentMessageBox(
            "确认删除",
            f"确定要删除以下任务吗？\n\n用户: {task.user}\n调度: {task.schedule}\n命令: {task.command[:50]}{'...' if len(task.command) > 50 else ''}",
            self
        )
        msg.yesButton.setText("删除")
        msg.cancelButton.setText("取消")
        
        if msg.exec_():
            success = self.crontab_manager.delete_task(task)
            
            if success:
                InfoBar.success(
                    title="删除成功",
                    content="定时任务已成功删除",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=2000,
                    parent=self
                )
                self._load_tasks()
            else:
                InfoBar.error(
                    title="删除失败",
                    content="无法删除定时任务，请检查用户权限",
                    orient=Qt.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )

    def _view_task_logs(self):
        task = self._get_selected_task()
        if not task:
            return
        
        log_analyzer = LogAnalyzer(self.ssh_client)
        logs = log_analyzer.get_task_logs(task.user, task.command, lines=50)
        
        log_text = f"=== 任务日志 ===\n"
        log_text += f"用户: {task.user}\n"
        log_text += f"调度: {task.schedule}\n"
        log_text += f"命令: {task.command}\n"
        log_text += "=" * 80 + "\n\n"
        
        if not logs:
            log_text += "未找到相关日志\n"
        else:
            for log in logs:
                status_indicator = "[INFO]"
                if log['status'] == 'error':
                    status_indicator = "[ERROR]"
                elif log['status'] == 'success':
                    status_indicator = "[SUCCESS]"
                
                log_text += f"{log['timestamp']} {status_indicator}\n"
                log_text += f"  {log['message']}\n"
                log_text += "-" * 80 + "\n"
        
        self.switchTo(self.logs_widget)
        self.log_text.setPlainText(log_text)

    def _load_system_logs(self):
        log_sources = ["/var/log/syslog", "/var/log/cron", "/var/log/messages"]
        all_logs = []
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"tail -n 100 {log_file} 2>/dev/null || echo ''"
            )
            if exit_code == 0 and content:
                all_logs.append(f"=== {log_file} ===\n{content}\n")
        
        self.log_text.setPlainText("\n".join(all_logs) if all_logs else "未找到系统日志")


def run_gui(ssh_client: SSHClient):
    setTheme(Theme.AUTO)
    
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = MainWindow(ssh_client)
    window.show()
    
    sys.exit(app.exec_())
