/**
 * e2e_front_lib/paths.ts — E2E 用例的代码根目录解析(唯一来源)
 *
 * 用例严禁写死仓库绝对路径。优先用环境变量 OMNI_E2E_REPO_ROOT 指定仓库根,
 * 未指定时按 cwd 推断(frontend 目录或其父目录), 均为运行时解析, 不含任何写死盘符/仓库名。
 *
 * 编辑历史: 2026-12-05 小欧 - 新建: 共享代码根解析, 供前端 E2E case 去除写死 BACKEND_DIR/FRONTEND_DIR
 *   — 小欧-2026-12-05
 */
import { existsSync } from 'node:fs';
import { basename, resolve } from 'node:path';

const resolveRepoRoot = (): string => {
  const envRoot = process.env.OMNI_E2E_REPO_ROOT?.trim();
  if (envRoot) return resolve(envRoot);
  const cwd = process.cwd();
  const name = basename(cwd).toLowerCase();
  if (name === 'frontend' || name === 'e2e_case' || name === 'e2e_front_lib')
    return resolve(cwd, '..');
  if (existsSync(resolve(cwd, 'frontend', 'package.json'))) return resolve(cwd);
  return resolve(cwd, '..');
};

/** 仓库根目录(后端与前端的共同父目录) */
export const REPO_ROOT = resolveRepoRoot();
/** 后端代码根目录 */
export const BACKEND_DIR = resolve(REPO_ROOT, 'backend');
/** 前端代码根目录 */
export const FRONTEND_DIR = resolve(REPO_ROOT, 'frontend');
